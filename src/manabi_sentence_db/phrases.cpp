// Canonical prefix codes on UTF-16LE phrases. The empty phrase escapes a
// literal code unit, including individual halves of a surrogate pair.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#if defined(__unix__) || defined(__APPLE__)
#include <sys/mman.h>
#endif
#include <unordered_map>
#include <vector>

namespace {
using Byte = unsigned char;
using U = uint32_t;
constexpr U prefix = 11, maxbits = 23, mask = (1u << maxbits) - 1;
constexpr auto name = "manabi.phrases.1";
void check(bool valid) {
    if (!valid)
        throw std::invalid_argument("Invalid compact phrase data");
}
U word(const Byte *p) { return p[0] | (U(p[1]) << 8); }
struct Entry {
    // The first six bytes hold short UTF-16 strings inline. Longer strings
    // use an offset in the shared pool. In v5-v9, a zero bit count selects
    // a subtable. In v10 this byte holds a context and a newline flag.
    U offset;
    uint16_t tail;
    Byte size;
    Byte bits;
};
static_assert(sizeof(Entry) == 8);
struct Code {
    U value, bits, id = 0;
};
struct Node {
    std::vector<std::pair<U, U>> children;
    Code code{};
};
// V9 reserves codebook length tags 128..138 for copies within one restart.
// Each tag specifies a length interval, followed by the extra length bits
// and a distance minus one in ceil(log2(produced units)) bits, capped at 12.
constexpr U copy_base[] = {2, 3, 4, 5, 6, 7, 8, 9, 10, 18, 50};
constexpr U copy_extra[] = {0, 0, 0, 0, 0, 0, 0, 0, 3, 5, 8};
constexpr U copy_count = sizeof(copy_base) / sizeof(U);
U distance_bits(U position) {
    return position <= 1 ? 0 : std::min(12u, 32u - __builtin_clz(position - 1));
}
#include "context_book.hpp"
struct Book {
    ContextBook context;
    std::vector<Entry> table;
    std::vector<Byte> strings;
    std::vector<Node> tree;
    std::vector<U> root;
    Code literal{};
    std::array<Code, copy_count> copies{};
    void insert(const Byte *p, U n, Code code) {
        if (!n) {
            check(!literal.bits);
            literal = code;
            return;
        }
        U &first = root[word(p)];
        if (!first) {
            first = tree.size();
            tree.emplace_back();
        }
        U state = first;
        for (U i = 2; i < n; i += 2) {
            U ch = word(p + i);
            auto &children = tree[state].children;
            auto it = std::find_if(children.begin(), children.end(),
                                   [ch](auto pair) { return pair.first == ch; });
            if (it != children.end())
                state = it->second;
            else {
                state = tree.size();
                children.emplace_back(ch, state);
                tree.emplace_back();
            }
        }
        check(!tree[state].code.bits && !tree[state].code.id);
        tree[state].code = code;
    }
    void load_context(const Byte *p, size_t n, bool encoder) {
        check(n >= 65540);
        U groups = word(p + 2);
        check(groups && groups <= 4096 && n >= 65540 + groups * 16);
        context.classes.assign(p + 4, p + 65540);
        for (Byte c : context.classes)
            check(c < 16);
        const Byte *lens = p + 65540, *end = p + n;
        p = lens + groups * 16;
        std::vector<U> widths;
        U entries = 0;
        size_t bytes = 0;
        for (U g = 0; g < groups; ++g) {
            check(p < end && *p <= 15);
            U count = 1u << *p++;
            entries += count;
            check(entries <= 1u << 20);
            for (U i = 0; i < count; ++i) {
                check(p < end && *p < 128 + copy_count);
                U size = *p < 128 ? 2 * U(*p) : 0;
                ++p;
                check(size <= size_t(end - p));
                if (size > 6)
                    bytes += size;
                p += size;
            }
        }
        check(p == end);
        table.reserve(entries);
        strings.reserve(bytes + 16);
        p = lens + groups * 16;
        bool escape = false;
        for (U g = 0; g < groups; ++g) {
            U width = *p++;
            widths.push_back(width);
            for (U i = 0; i < (1u << width); ++i) {
                U tag = *p++, size = tag < 128 ? tag * 2 : 0;
                Code code{i, width, g + 1};
                Entry e{0, 0, Byte(size), 0};
                if (tag >= 128) {
                    U k = tag - 128;
                    check(!copies[k].id);
                    copies[k] = code;
                    e = {copy_base[k], uint16_t(copy_extra[k]), 1, 0};
                } else {
                    if (size == 0) {
                        check(!escape && !width);
                        escape = true;
                        literal = code;
                    } else {
                        // The low nibble selects the next code table. Flag
                        // expansions containing a row boundary for short reads.
                        e.bits = context.classes[word(p + size - 2)];
                        for (U j = 0; j < size; j += 2)
                            if (word(p + j) == 10)
                                e.bits |= 16;
                        if (encoder)
                            insert(p, size, code);
                        if (size <= 6)
                            std::memcpy(&e, p, size);
                        else {
                            e.offset = strings.size();
                            strings.insert(strings.end(), p, p + size);
                        }
                    }
                }
                table.push_back(e);
                p += size;
            }
        }
        check(escape);
        for (auto c : copies)
            check(c.id);
        strings.resize(bytes + 16);
        context.build(lens, widths, encoder);
        for (auto &node : tree)
            std::sort(node.children.begin(), node.children.end());
    }
    void load(const Byte *p, size_t n, bool encoder) {
        check(n > 0 && n < 32 * 1024 * 1024);

        if (encoder) {
            root.resize(65536);
            tree.emplace_back();
        }
        if (n >= 2 && !p[0] && p[1] == 'C')
            return load_context(p, n, encoder);
        table.resize(1u << prefix);
        U base = 0, last = 0, escapes = 0;
        size_t pool_bytes = 0;
        // The canonical order groups all codes of the same length together.
        // Size the secondary tables to the longest code under each prefix.
        for (size_t i = 0; i < n;) {
            check(n - i >= 2);
            U bits = p[i];
            check(bits && bits <= maxbits && base <= mask);
            if (bits > prefix)
                table[base >> (maxbits - prefix)].size = maxbits - bits + 1;
            base += 1u << (maxbits - bits);
            check(p[i + 1] < 128 + copy_count);
            U length = p[i + 1] < 128 ? 2 * U(p[i + 1]) : 0;
            check(length <= 254 && length <= n - i - 2);
            if (length > 6)
                pool_bytes += length;
            i += 2 + length;
        }
        // Allocate once. Growing these two arrays geometrically leaves
        // several large transient allocations at reader startup.
        size_t entries = table.size();
        for (const auto &entry : table)
            if (entry.size)
                entries += 1u << (maxbits - prefix - (entry.size - 1));
        table.reserve(entries);
        strings.reserve(pool_bytes + 16);
        base = 0;
        U id = 0;
        while (n) {
            check(n >= 2);
            U bits = *p++, tag = *p++, length = tag < 128 ? 2 * tag : 0;
            n -= 2;
            check(bits && bits <= maxbits && bits >= last && length <= n && length <= 254);
            last = bits;
            U width = 1u << (maxbits - bits);
            check(base + width <= mask + 1);
            Code code{base >> (maxbits - bits), bits, id++};
            if (!tag)
                ++escapes;
            if (encoder && tag < 128)
                insert(p, length, code);
            Entry e{0, 0, Byte(length), Byte(bits)};
            if (tag >= 128) {
                U k = tag - 128;
                check(k < copy_count && !copies[k].bits);
                copies[k] = code;
                // Ordinary UTF-16 expansions always have even sizes.
                e = {copy_base[k], uint16_t(copy_extra[k]), 1, Byte(bits)};
            } else if (length <= 6)
                std::memcpy(&e, p, length);
            else {
                e.offset = strings.size();
                strings.insert(strings.end(), p, p + length);
            }
            U index = base >> (maxbits - prefix);
            if (bits <= prefix) {
                std::fill_n(table.begin() + index, 1u << (prefix - bits), e);
            } else {
                check(!table[index].bits && table[index].size);
                U shift = table[index].size - 1;
                if (!table[index].offset) {
                    table[index].offset = table.size();
                    table.resize(table.size() + (1u << (maxbits - prefix - shift)));
                }
                U pos = table[index].offset + ((base & ((1u << (maxbits - prefix)) - 1)) >> shift);
                check(width >> shift);
                std::fill_n(table.begin() + pos, width >> shift, e);
            }
            p += length;
            n -= length;
            base += width;
        }
        // Permit a wide load for the last short expansion in the pool.
        strings.resize(strings.size() + 16);
        check(base == mask + 1 && escapes == 1);
        for (auto code : copies)
            check(bool(code.bits) == bool(copies[0].bits));
        for (auto &node : tree)
            std::sort(node.children.begin(), node.children.end());
    }
    std::vector<Byte> encode(const Byte *p, size_t n, std::vector<U> *tokens) const {
        check(n % 2 == 0 && n <= 8 * 1024 * 1024 && !tree.empty());
        struct Step {
            U cost, next;
            Code code;
            U suffix = 0, bits = 0;
        };
        U count = n / 2;
        std::vector<Step> best(count + 1);
        std::vector<int> previous;
        if (copies[0].bits || !context.codes.empty()) {
            std::array<int, 1024> last;
            last.fill(-1);
            previous.resize(count, -1);
            for (U i = 0; i + 1 < count; ++i) {
                U hash = (word(p + 2*i) * 517 + word(p + 2*i + 2) * 31) & 1023;
                previous[i] = last[hash];
                last[hash] = int(i);
            }
        }
        for (U i = count; i-- > 0;) {
            U ch = word(p + i * 2);
            auto &choice = best[i];
            bool adaptive = !context.codes.empty();
            U ctx = adaptive && i ? context.classes[word(p + 2*i - 2)] : 0;
            auto resolve = [&](Code c) { return adaptive ? context.resolve(c, ctx) : c; };
            Code escape = resolve(literal);
            choice = {escape.bits + 16 + best[i + 1].cost, i + 1, escape};
            U state = root[ch];
            for (U j = i + 1; state; ++j) {
                const auto &node = tree[state];
                if (node.code.bits || (adaptive && node.code.id)) {
                    auto code = resolve(node.code);
                    if (code.bits + best[j].cost < choice.cost)
                        choice = {code.bits + best[j].cost, j, code};
                }
                if (j == count || node.children.empty())
                    break;
                U next = word(p + 2 * j);
                const auto &v = node.children;
                auto it = std::lower_bound(v.begin(), v.end(), std::pair<U, U>{next, 0});
                if (it == v.end() || it->first != next)
                    break;
                state = it->second;
            }
            if (previous.empty())
                continue;
            // The nearest occurrence has the cheapest distance. In v10
            // truncated binary spends one bit less on the closest matches.
            U covered = 1, probes = 0, bits = distance_bits(i);
            U limit = std::min(305u, count - i);
            for (int at = previous[i]; at >= 0 && i - at <= 4096 && covered < limit &&
                 probes++ < 32; at = previous[at]) {
                U length = 0;
                while (length < limit && word(p + 2*(at + length)) == word(p + 2*(i + length)))
                    ++length;
                while (covered < length) {
                    U len = ++covered;
                    U k = len < 10 ? len - 2 : len < 18 ? 8 : len < 50 ? 9 : 10;
                    U cut = adaptive ? (1u << bits) - std::min(i, 4096u) : 0;
                    U dist = i - at - 1;
                    U used = bits - (dist < cut);
                    U extra = used + copy_extra[k];
                    Code code = resolve(copies[k]);
                    U cost = code.bits + extra + best[i + len].cost;
                    if (cost < choice.cost)
                        choice = {cost, i + len, code,
                                  ((len - copy_base[k]) << used) | (dist < cut ? dist : dist + cut), extra};
                }
            }
        }
        std::vector<Byte> result;
        result.reserve(4 + (best[0].cost + 7) / 8);
        for (U k = 0; k < 32; k += 8)
            result.push_back(count >> k);
        uint64_t acc = 0;
        U pending = 0;
        auto emit = [&](Code code) {
            acc = (acc << code.bits) | code.value;
            pending += code.bits;
            while (pending >= 8) {
                pending -= 8;
                result.push_back(acc >> pending);
            }
        };
        for (U i = 0; i < count; i = best[i].next) {
            auto c = best[i].code;
            if (tokens)
                tokens->push_back(c.id);
            emit(c);
            if (best[i].bits)
                emit({best[i].suffix, best[i].bits});
            if (context.codes.empty() ? (c.bits == literal.bits && c.value == literal.value)
                                      : c.id == literal.id)
                emit({word(p + 2 * i), 16});
        }
        if (pending)
            result.push_back(acc << (8 - pending));
        return result;
    }
    // Eight rows per restart. Each directory entry holds the cumulative
    // byte count of encoded groups, excluding the directory itself.
    std::vector<Byte> groups(const Byte *p, size_t n, std::vector<U> *tokens = nullptr) const {
        check(n % 2 == 0);
        std::vector<Byte> directory, data;
        size_t first = 0;
        U rows = 0;
        for (size_t i = 0; i <= n; i += 2) {
            if (i < n && word(p + i) != 10)
                continue;
            ++rows;
            if (rows % 8 && i < n)
                continue;
            auto group = encode(p + first, i - first, tokens);
            data.insert(data.end(), group.begin(), group.end());
            check(data.size() <= 65535 && rows <= 32);
            directory.push_back(data.size());
            directory.push_back(data.size() >> 8);
            first = i + 2;
        }
        directory.insert(directory.end(), data.begin(), data.end());
        return directory;
    }
    template <bool adaptive, bool partial = false, class Allocate>
    void expand(const Byte *p, size_t n, int group, Allocate allocate,
                U lines = 0, U *used = nullptr) const {
        U bytes;
        if (group == -1) {
            check(n >= 4);
            bytes = word(p) | (word(p + 2) << 16);
            p += 4;
            n -= 4;
        } else {
            // Each v6 entry holds a 12-bit end and a 12-bit UTF-16 length.
            check(n >= 12 && group >= 0 && group < 4);
            auto entry = p + 3 * group;
            U start = group ? word(entry - 3) & 4095 : 0;
            U end = word(entry) & 4095;
            check(start <= end && end <= n - 12 && (word(p + 9) & 4095) == n - 12);
            bytes = word(entry + 1) >> 4;
            p += 12 + start;
            n = end - start;
        }
        check(bytes <= 4 * 1024 * 1024);
        bytes *= 2;
        const Byte *end = p + n;
        uint64_t acc = 0;
        int have = 0;
        constexpr U needed = adaptive ? 32 : maxbits;
        U ctx = 0;
        auto refill = [&]() {
            if (have >= int(needed))
                return;
            if (end - p >= 4) {
                U v = U(p[0]) << 24 | U(p[1]) << 16 | U(p[2]) << 8 | p[3];
                p += 4;
                acc = (acc << 32) | v;
                have += 32;
            } else
                while (have < int(needed) && p < end) {
                    acc = (acc << 8) | *p++;
                    have += 8;
                }
        };
        auto dst = allocate(bytes);
        const auto begin = dst;
        if (!dst)
            return;
        while (bytes) {
            refill();
            check(have > 0);
            auto start = dst;
            Entry e;
            if constexpr (adaptive) {
                U key = (acc << (64 - have)) >> 32;
                constexpr U high = ContextBook::prefix_bits;
                auto slot = context.slots[(ctx << high) + (key >> (32 - high))];
                if (!slot.bits)
                    slot = context.slots[slot.first + ((key << high) >> (32 - slot.width))];
                check(slot.bits && have >= int(slot.bits));
                have -= slot.bits;
                e = table[slot.first + (U(acc >> have) & ((1u << slot.width) - 1))];
                ctx = e.bits & 15;
            } else {
                U key = (acc << (64 - have)) >> (64 - maxbits);
                e = table[key >> (maxbits - prefix)];
                if (!e.bits)
                    e = table[e.offset + ((key & ((1u << (maxbits - prefix)) - 1)) >> (e.size - 1))];
                check(have >= e.bits && e.bits);
                have -= e.bits;
            }
            if (!e.size) {
                refill();
                check(have >= 16);
                have -= 16;
                U v = acc >> have;
                *dst++ = v;
                *dst++ = v >> 8;
                if constexpr (adaptive)
                    ctx = context.classes[v & 65535];
                bytes -= 2;
            } else if (e.size == 1) {
                U units = U(dst - begin) / 2;
                U bits = distance_bits(units);
                refill();
                U distance, length;
                if constexpr (adaptive) {
                    check(units && have >= int(e.tail));
                    have -= e.tail;
                    length = e.offset + (U(acc >> have) & ((1u << e.tail) - 1));
                    U cut = (1u << bits) - std::min(units, 4096u);
                    U value = have ? U((acc << (64 - have)) >> 32) : 0;
                    U d = bits ? value >> (32 - bits) : 0;
                    bool short_code = (d >> 1) < cut;
                    check(have >= int(bits - short_code));
                    have -= bits - short_code;
                    distance = 1 + (short_code ? d >> 1 : d - cut);
                } else {
                    check(have >= int(bits + e.tail));
                    have -= bits + e.tail;
                    U suffix = U(acc >> have);
                    length = e.offset + ((suffix >> bits) & ((1u << e.tail) - 1));
                    distance = 1 + (suffix & ((1u << bits) - 1));
                }
                check(distance <= units && length * 2 <= bytes);
                auto from = dst - 2 * distance;
                bytes -= length * 2;
                // Forward copies may overlap, including a run of one unit.
                if (length <= distance) {
                    std::memcpy(dst, from, length * 2);
                    dst += length * 2;
                } else {
                    for (U j = 0; j < length * 2; ++j)
                        *dst++ = *from++;
                }
                if constexpr (adaptive)
                    ctx = context.classes[word(dst - 2)];
            } else {
                check(e.size <= bytes);
                if (e.size <= 6) {
                    // One wide store on the common path. Subsequent
                    // symbols overwrite the unused trailing bytes.
                    if (bytes >= 8)
                        std::memcpy(dst, &e, 8);
                    else
                        std::memcpy(dst, &e, e.size);
                } else if (e.size <= 16 && bytes >= 16) {
                    std::memcpy(dst, strings.data() + e.offset, 16);
                } else
                    std::memcpy(dst, strings.data() + e.offset, e.size);
                dst += e.size;
                bytes -= e.size;
            }
            if constexpr (partial) {
                if (e.size <= 1 || (e.bits & 16)) {
                    for (auto q = start; q < dst; q += 2) {
                        if (word(q) == 10 && !--lines) {
                            *used = U(q - begin);
                            return;
                        }
                    }
                }
            }
        }
        if constexpr (partial)
            check(false);
        check(p == end && have < 8 && (acc & ((1u << have) - 1)) == 0);
    }
    template <class Allocate>
    void inflate_to(const Byte *p, size_t n, int group, Allocate allocate) const {
        if (context.slots.empty())
            expand<false>(p, n, group, allocate);
        else
            expand<true>(p, n, group, allocate);
    }
    void inflate(const Byte *p, size_t n, int group, std::vector<Byte> &raw) const {
        inflate_to(p, n, group, [&raw](U bytes) {
            raw.resize(bytes);
            return raw.data();
        });
    }
    PyObject *decode(const Byte *p, size_t n, int group) const {
        PyObject *result = nullptr;
        try {
            inflate_to(p, n, group, [&result](U bytes) {
                result = PyBytes_FromStringAndSize(nullptr, bytes);
                return result ? reinterpret_cast<Byte *>(PyBytes_AS_STRING(result)) : nullptr;
            });
        } catch (...) {
            Py_XDECREF(result);
            throw;
        }
        return result;
    }
};
void destroy(PyObject *obj) { delete static_cast<Book *>(PyCapsule_GetPointer(obj, name)); }
PyObject *load(PyObject *, PyObject *args) {
    const Byte *p;
    Py_ssize_t n;
    int encoder = 0;
    if (!PyArg_ParseTuple(args, "y#|p", &p, &n, &encoder))
        return nullptr;
    try {
        auto b = std::make_unique<Book>();
        b->load(p, n, encoder);
        auto result = PyCapsule_New(b.get(), name, destroy);
        if (result)
            b.release();
        return result;
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
template <bool encode, bool trace = false> PyObject *transform(PyObject *, PyObject *args) {
    const Byte *p;
    Py_ssize_t n;
    PyObject *model;
    int group = -1;
    if (!PyArg_ParseTuple(args, encode ? "Oy#" : "Oy#|i", &model, &p, &n, &group))
        return nullptr;
    auto b = static_cast<Book *>(PyCapsule_GetPointer(model, name));
    if (!b)
        return nullptr;
    try {
        if constexpr (encode) {
            std::vector<Byte> data;
            std::vector<U> tokens;
            PyThreadState *saved = PyEval_SaveThread();
            try {
                data = b->groups(p, n, trace ? &tokens : nullptr);
            } catch (...) {
                PyEval_RestoreThread(saved);
                throw;
            }
            PyEval_RestoreThread(saved);
            if constexpr (trace)
                return PyBytes_FromStringAndSize((char *)tokens.data(), tokens.size() * sizeof(U));
            return PyBytes_FromStringAndSize((char *)data.data(), data.size());
        } else
            return b->decode(p, n, group);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
// Read an early prefix of one eight-sentence restart. Full decoding is
// still used for verification, complete scans and later rows.
PyObject *read_lines(PyObject *, PyObject *args) {
    const Byte *p;
    Py_ssize_t n;
    PyObject *model;
    int group, lines;
    if (!PyArg_ParseTuple(args, "Oy#ii", &model, &p, &n, &group, &lines))
        return nullptr;
    auto b = static_cast<Book *>(PyCapsule_GetPointer(model, name));
    if (!b)
        return nullptr;
    try {
        check(!b->context.slots.empty() && group >= 0 && group < 4 && lines > 0 && lines < 8);
        Byte buffer[8192];
        U used = 0;
        b->expand<true, true>(p, n, group, [&](U bytes) {
            check(bytes <= sizeof(buffer));
            return buffer;
        }, lines, &used);
        int order = -1;
        return PyUnicode_DecodeUTF16((const char *)buffer, used, "strict", &order);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
// Each gap is represented by its highest set bit and the remaining bits.
// The former uses a learned distribution selected by an exponential moving
// average of preceding gaps. Each skip chunk restarts independently.
constexpr U classes = 32, total = 4096;
struct Gaps {
    struct Range {
        uint16_t start, freq;
    };
    Range ranges[classes][32];
    Byte lookup[classes][total];
    void load(const Byte *p, size_t n) {
        check(n == classes * 32 * 2);
        for (U i = 0; i < classes; ++i) {
            U lo = 0;
            for (U j = 0; j < 32; ++j, p += 2) {
                U hi = word(p);
                check(hi > lo && hi <= total);
                ranges[i][j] = {uint16_t(lo), uint16_t(hi - lo)};
                std::fill(lookup[i] + lo, lookup[i] + hi, Byte(j));
                lo = hi;
            }
            check(lo == total);
        }
    }
};
constexpr auto gap_name = "manabi.gaps.1";
void free_gaps(PyObject *obj) { delete static_cast<Gaps *>(PyCapsule_GetPointer(obj, gap_name)); }
PyObject *gap_load(PyObject *, PyObject *args) {
    const Byte *p;
    Py_ssize_t n;
    if (!PyArg_ParseTuple(args, "y#", &p, &n))
        return nullptr;
    try {
        auto g = std::make_unique<Gaps>();
        g->load(p, n);
        auto obj = PyCapsule_New(g.get(), gap_name, free_gaps);
        if (obj)
            g.release();
        return obj;
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
U context(uint64_t avg) { return 63 - __builtin_clzll(avg) - 4; }
void put16(std::vector<Byte> &out, U n) {
    out.push_back(n);
    out.push_back(n >> 8);
}
// A skip chunk contains at most 4096 strictly increasing uint32 IDs.
// Encoding needs gaps, while filtering needs the cumulative IDs.
template <bool cumulative>
U read_varints(const Byte *p, Py_ssize_t n, U *values, uint64_t &sum) {
    U count = 0, shift = 0, value = 0;
    for (Py_ssize_t i = 0; i < n; ++i) {
        check(shift < 28 || (shift == 28 && p[i] < 16));
        value |= U(p[i] & 127) << shift;
        shift += 7;
        if (p[i] < 128) {
            check(count < 4096 && (!count || value));
            sum += value;
            values[count++] = cumulative ? U(sum) : value;
            shift = value = 0;
        }
    }
    check(!shift && count && sum <= UINT32_MAX);
    return count;
}
std::vector<Byte> pack_gaps(const Gaps *g, const Byte *p, Py_ssize_t n) {
    U gaps[4096];
    uint64_t sum = 0;
    U count = read_varints<false>(p, n, gaps, sum);
    check(count >= 2);
    U initial = U((sum - gaps[0]) / (count - 1));
    uint64_t avg = uint64_t(initial) * 16;
    Byte contexts[4096];
    for (U i = 1; i < count; ++i) {
        contexts[i] = context(avg);
        avg += gaps[i] - (avg >> 4);
    }
    std::vector<Byte> out;
    put16(out, count);
    put16(out, initial);
    put16(out, initial >> 16);
    put16(out, 0);
    put16(out, 0);
    U state = 65536;
    auto emit = [&](U start, U freq, U bits) {
        if (!bits)
            return;
        if ((state >> (32 - bits)) >= freq) {
            put16(out, state);
            state >>= 16;
        }
        state = ((state / freq) << bits) + state % freq + start;
    };
    for (U i = count; i-- > 1;) {
        U gap = gaps[i], k = 31 - __builtin_clz(gap);
        U lower = gap ^ (1u << k);
        if (k > 16)
            emit(lower >> 16, 1, k - 16);
        emit(lower & 65535, 1, std::min(16u, k));
        auto range = g->ranges[contexts[i]][k];
        emit(range.start, range.freq, 12);
    }
    for (U i = 0; i < 4; ++i)
        out[6 + i] = state >> (8 * i);
    return out;
}
PyObject *encode_gaps(PyObject *, PyObject *args) {
    PyObject *model;
    const Byte *p;
    Py_ssize_t n;
    if (!PyArg_ParseTuple(args, "Oy#", &model, &p, &n))
        return nullptr;
    auto g = static_cast<Gaps *>(PyCapsule_GetPointer(model, gap_name));
    if (!g)
        return nullptr;
    try {
        auto out = pack_gaps(g, p, n);
        return PyBytes_FromStringAndSize((char *)out.data(), out.size());
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
// Packed IDs use native byte order only inside this process. They are never
// written back to SQLite. Only the driving posting needs Python integers.
PyObject *posting_result(const U *values, U count, bool packed) {
    if (packed)
        return PyBytes_FromStringAndSize(reinterpret_cast<const char *>(values), count * sizeof(U));
    auto result = PyList_New(count);
    if (!result)
        return nullptr;
    for (U i = 0; i < count; ++i) {
        auto item = PyLong_FromUnsignedLong(values[i]);
        if (!item) {
            Py_DECREF(result);
            return nullptr;
        }
        PyList_SET_ITEM(result, i, item);
    }
    return result;
}
PyObject *decode_varints(PyObject *, PyObject *args) {
    const Byte *p;
    Py_ssize_t n;
    int packed;
    if (!PyArg_ParseTuple(args, "y#p", &p, &n, &packed))
        return nullptr;
    try {
        U values[4096];
        uint64_t sum = 0;
        U count = read_varints<true>(p, n, values, sum);
        return posting_result(values, count, packed);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
PyObject *decode_gaps(PyObject *, PyObject *args) {
    PyObject *model;
    const Byte *p;
    Py_ssize_t n;
    U first;
    int limit, packed = 0;
    if (!PyArg_ParseTuple(args, "Oy#Ii|p", &model, &p, &n, &first, &limit, &packed))
        return nullptr;
    auto g = static_cast<Gaps *>(PyCapsule_GetPointer(model, gap_name));
    if (!g)
        return nullptr;
    try {
        check(n >= 10 && n % 2 == 0 && limit >= 0);
        U count = word(p), state = word(p + 6) | (word(p + 8) << 16);
        uint64_t avg = uint64_t(word(p + 2) | (word(p + 4) << 16)) * 16;
        check(count >= 2 && count <= 4096 && avg && state >= 65536);
        auto consume = [&](U start, U freq, U bits) {
            state = freq * (state >> bits) + (state & ((1u << bits) - 1)) - start;
            if (state < 65536) {
                check(n >= 12);
                n -= 2;
                state = (state << 16) | word(p + n);
            }
        };
        U values[4096];
        U wanted = std::min(count, U(limit));
        values[0] = first;
        for (U i = 1; i < wanted; ++i) {
            U c = context(avg);
            U k = g->lookup[c][state & 4095];
            auto range = g->ranges[c][k];
            consume(range.start, range.freq, 12);
            U bits = std::min(16u, k);
            U gap = (1u << k) | (state & ((1u << bits) - 1));
            consume(state & ((1u << bits) - 1), 1, bits);
            if (k > 16) {
                gap |= (state & ((1u << (k - 16)) - 1)) << 16;
                consume(state & ((1u << (k - 16)) - 1), 1, k - 16);
            }
            avg += gap - (avg >> 4);
            check(values[i - 1] <= UINT32_MAX - gap);
            values[i] = values[i - 1] + gap;
        }
        if (wanted == count)
            check(n == 10 && state == 65536);
        return posting_result(values, wanted, packed);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
// Merge a sorted candidate slice with the current filter chunk. Return
// references to the original candidate IDs, including any repeated hits.
PyObject *match_posting(PyObject *, PyObject *args) {
    const Byte *p;
    Py_ssize_t n, start, end;
    PyObject *items;
    if (!PyArg_ParseTuple(args, "y#O!nn", &p, &n, &PyList_Type, &items, &start, &end))
        return nullptr;
    if (n % sizeof(U) || n > 4096 * Py_ssize_t(sizeof(U)) ||
        start < 0 || end < start || end > PyList_GET_SIZE(items))
        return PyErr_Format(PyExc_ValueError, "Invalid posting slice");
    auto result = PyList_New(0);
    if (!result)
        return nullptr;
    const Byte *stop = p + n;
    for (auto i = start; i < end && p < stop; ++i) {
        auto item = PyList_GET_ITEM(items, i);
        if (!PyLong_CheckExact(item)) {
            Py_DECREF(result);
            return PyErr_Format(PyExc_TypeError, "Expected integer sentence IDs");
        }
        auto sid = PyLong_AsUnsignedLong(item);
        if (PyErr_Occurred()) {
            Py_DECREF(result);
            return nullptr;
        }
        while (p < stop) {
            U value;
            std::memcpy(&value, p, sizeof(value));
            if (value >= sid) {
                if (value == sid && PyList_Append(result, item) < 0) {
                    Py_DECREF(result);
                    return nullptr;
                }
                break;
            }
            p += sizeof(value);
        }
    }
    return result;
}
// Locate a single work row without materializing the other JSON documents.
PyObject *work_line(PyObject *, PyObject *args) {
    const char *p;
    Py_ssize_t n;
    int index;
    if (!PyArg_ParseTuple(args, "y#i", &p, &n, &index))
        return nullptr;
    const char *end = p + n;
    while (index >= 0) {
        auto stop = static_cast<const char *>(std::memchr(p, '\n', end - p));
        if (!index)
            return PyBytes_FromStringAndSize(p, (stop ? stop : end) - p);
        if (!stop)
            break;
        p = stop + 1;
        --index;
    }
    return PyErr_Format(PyExc_ValueError, "Missing compact work row");
}
#include "compact_streams.hpp"
#include "resident_index.hpp"
#include "citations.hpp"
#include "linked_headers.hpp"

PyMethodDef methods[] = {{"index_create", resident::create, METH_VARARGS, nullptr},
                         {"group_posting", resident::group_posting, METH_VARARGS, nullptr},
                         {"row_mask", resident::row_mask, METH_VARARGS, nullptr},
                         {"index_scan", resident::scan, METH_VARARGS, nullptr},
                         {"index_append", resident::append, METH_VARARGS, nullptr},
                         {"index_finish", resident::finish, METH_VARARGS, nullptr},
                         {"citation_events", stream<citations::pack<true>>, METH_VARARGS, nullptr},
                         {"pack_citations", stream<citations::pack<false>>, METH_VARARGS, nullptr},
                         {"unpack_citations", stream<citations::unpack>, METH_VARARGS, nullptr},
                         {"header_events", stream<linked::pack<true>>, METH_VARARGS, nullptr},
                         {"pack_linked", stream<linked::pack<false>>, METH_VARARGS, nullptr},
                         {"unpack_linked", stream<linked::unpack>, METH_VARARGS, nullptr},
                         {"pack_header", stream<pack_header>, METH_VARARGS, nullptr},
                         {"unpack_header", stream<unpack_header>, METH_VARARGS, nullptr},
                         {"pack_lists", stream<pack_lists>, METH_VARARGS, nullptr},
                         {"unpack_lists", stream<unpack_lists>, METH_VARARGS, nullptr},
                         {"work_line", work_line, METH_VARARGS, nullptr},
                         {"gap_load", gap_load, METH_VARARGS, nullptr},
                         {"encode_gaps", encode_gaps, METH_VARARGS, nullptr},
                         {"decode_gaps", decode_gaps, METH_VARARGS, nullptr},
                         {"decode_varints", decode_varints, METH_VARARGS, nullptr},
                         {"match_posting", match_posting, METH_VARARGS, nullptr},
                         {"load", load, METH_VARARGS, nullptr},
                         {"phrase_tokens", transform<true, true>, METH_VARARGS, nullptr},
                         {"encode", transform<true>, METH_VARARGS, nullptr},
                         {"read_lines", read_lines, METH_VARARGS, nullptr},
                         {"decode", transform<false>, METH_VARARGS, nullptr},
                         {nullptr, nullptr, 0, nullptr}};
PyModuleDef mod = {PyModuleDef_HEAD_INIT, "_manabi_phrases", nullptr, -1, methods};
} // namespace
PyMODINIT_FUNC PyInit__manabi_phrases() { return PyModule_Create(&mod); }
