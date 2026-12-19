// V7 rebuilds frequent script-run postings from the text of an immutable
// generation. Scanner threads only read the vocabulary. A single reducer
// visits their hits in sentence order, independent of scheduling.
namespace resident {
constexpr auto capsule = "manabi.resident.1";
using Buffer = std::vector<Byte>;

// Keep scratch out of the general allocator. A mapping belongs to one
// batch of lists and is returned as soon as the batch finishes packing.
std::shared_ptr<Byte[]> temporary_arena(size_t size) {
#ifdef MAP_ANONYMOUS
    void *base = mmap(nullptr, size, PROT_READ | PROT_WRITE,
                      MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (base == MAP_FAILED)
        throw std::bad_alloc();
    return std::shared_ptr<Byte[]>(static_cast<Byte *>(base),
                                   [size](Byte *p) { munmap(p, size); });
#else
    return std::shared_ptr<Byte[]>(new Byte[size]);
#endif
}

struct Posting {
    U last = UINT32_MAX, count = 0;
    // Allocate groups of lists together. Once a group has been encoded,
    // its large temporary allocation can return to the operating system.
    std::shared_ptr<Byte[]> arena;
    Byte *data = nullptr;
    size_t used = 0, capacity = 0;
    void emit(Byte v) {
        check(used < capacity);
        data[used++] = v;
    }
    std::vector<U> starts;
    void add(U sid) {
        if (sid == last)
            return;
        bool begin = count % 4096 == 0;
        if (begin)
            starts.push_back(sid);
        U delta = begin ? sid : sid - last;
        while (delta >= 128) {
            emit(Byte(delta) | 128);
            delta >>= 7;
        }
        emit(delta);
        ++count;
        last = sid;
    }
    Buffer pack(const Gaps &gaps, U expected) const {
        check(count == expected && count > 0 && starts.size() <= 65535);
        Buffer result;
        result.reserve(3 + 8 * starts.size() + used);
        result.push_back(1);
        put16(result, starts.size());
        result.resize(3 + 8 * starts.size());
        size_t pos = 0;
        for (size_t i = 0; i < starts.size(); ++i) {
            size_t start = pos;
            U rows = std::min(4096u, count - U(i) * 4096);
            U left = rows;
            while (left) {
                check(pos < used);
                if (data[pos++] < 128)
                    --left;
            }
            auto p = data + start;
            size_t size = pos - start;
            auto compressed = rows >= 2 && size > 16 ? pack_gaps(&gaps, p, size) : Buffer{};
            size_t offset = 3 + 8 * i;
            U tagged;
            if (!compressed.empty() && compressed.size() + 1 < size) {
                tagged = ((compressed.size() + 1) << 1) | 1;
                result.push_back(0xa5);
                result.insert(result.end(), compressed.begin(), compressed.end());
            } else {
                tagged = size << 1;
                result.insert(result.end(), p, p + size);
            }
            for (U j = 0; j < 4; ++j) {
                result[offset + j] = starts[i] >> (j * 8);
                result[offset + 4 + j] = tagged >> (j * 8);
            }
        }
        check(pos == used);
        return result;
    }
};

struct Index {
    // Capacity is fixed before constructing views into these strings.
    std::vector<std::string> terms;
    std::unordered_map<std::string_view, U> ids;
    std::array<U, 65536> single{};
    std::vector<Posting> postings;
    U sid = 0;
    bool frozen = false;

    void add_term(const char *p, size_t n) {
        check(n && n <= 32 && n % 2 == 0);
        terms.emplace_back(p, n);
        U id = terms.size(); // zero terminates each sentence
        check(ids.emplace(terms.back(), id).second);
        if (n == 2)
            single[word(reinterpret_cast<const Byte *>(p))] = id;
    }
    // Match the character classes of _RAW_RUN_RE exactly. Length and
    // leading-digit restrictions are implicit in the persisted vocabulary.
    static int family(U x) {
        if ((x >= 0x4e00 && x <= 0x9fff) || x == 0x3005)
            return 1;
        if ((x >= 0x30a1 && x <= 0x30f4) || x == 0x30fc)
            return 2;
        if (x >= 0x3041 && x <= 0x3096)
            return 3;
        if ((x >= '0' && x <= '9') || ((x | 32) >= 'a' && (x | 32) <= 'z'))
            return 4;
        return 0;
    }
    void tokenize(const Byte *p, size_t n, std::vector<U> &hits) const {
        check(n % 2 == 0);
        for (size_t i = 0; i < n;) {
            U c = word(p + i);
            auto type = family(c);
            size_t start = i;
            i += 2;
            if (!type) {
                if (c == 10)
                    hits.push_back(0);
                continue;
            }
            while (i < n && family(word(p + i)) == type)
                i += 2;
            if (i == start + 2) {
                if (single[c])
                    hits.push_back(single[c]);
            } else if (i - start <= 32) {
                auto it = ids.find(
                    std::string_view(reinterpret_cast<const char *>(p + start), i - start));
                if (it != ids.end())
                    hits.push_back(it->second);
            }
        }
        hits.push_back(0);
    }
    void block(const Book &plain, const Book &paired, const Byte *p, size_t n, Buffer &raw,
               std::vector<U> &hits) const {
        check(n > 0);
        if (*p == 254) {
            check(n >= 2 && 2u + p[1] <= n);
            size_t start = 2u + p[1];
            for (int i = 0; i < 4; ++i) {
                paired.inflate(p + start, n - start, i, raw);
                tokenize(raw.data(), raw.size(), hits);
            }
        } else if (*p == 255) {
            check(n >= 4);
            size_t start = 4;
            U groups = (p[1] + 7) / 8;
            check(groups && groups <= 4 && n >= start + 2 * groups);
            auto dir = p + start;
            start += 2 * groups;
            U prev = 0;
            for (U i = 0; i < groups; ++i) {
                U end = word(dir + 2 * i);
                check(prev <= end && end <= n - start);
                plain.inflate(p + start + prev, end - prev, -1, raw);
                tokenize(raw.data(), raw.size(), hits);
                prev = end;
            }
            check(start + prev == n);
        } else {
            check(*p == 0);
            tokenize(p + 1, n - 1, hits);
        }
    }
};

void destroy_index(PyObject *obj) {
    delete static_cast<Index *>(PyCapsule_GetPointer(obj, capsule));
}
PyObject *create(PyObject *, PyObject *args) {
    PyObject *keys;
    U sentences;
    if (!PyArg_ParseTuple(args, "OI", &keys, &sentences))
        return nullptr;
    if (!PyTuple_Check(keys))
        return PyErr_Format(PyExc_TypeError, "Expected tuple of terms");
    try {
        size_t n = PyTuple_GET_SIZE(keys);
        check(n <= UINT32_MAX);
        auto idx = std::make_unique<Index>();
        idx->terms.reserve(n);
        idx->ids.reserve(n * 2);
        idx->postings.resize(n);
        for (size_t start = 0; start < n; start += 256) {
            size_t end = std::min(n, start + 256), total = 0;
            for (size_t i = start; i < end; ++i) {
                auto pair = PyTuple_GET_ITEM(keys, i);
                check(PyTuple_Check(pair) && PyTuple_GET_SIZE(pair) == 2);
                auto key = PyTuple_GET_ITEM(pair, 0);
                check(PyBytes_Check(key));
                idx->add_term(PyBytes_AS_STRING(key), PyBytes_GET_SIZE(key));
                auto count = PyTuple_GET_ITEM(pair, 1);
                check(PyLong_Check(count));
                auto df = PyLong_AsUnsignedLong(count);
                check(df > 0 && df <= sentences && df <= 65535u * 4096);
                // Deltas within chunks sum to less than the corpus size.
                // At most N/128 of them require a second byte, N/16384
                // a third, etc. Chunk starts are absolute 32-bit IDs.
                size_t bound = df + 4 * ((df + 4095) / 4096);
                for (U rest = sentences >> 7; rest; rest >>= 7)
                    bound += std::min<size_t>(df, rest);
                idx->postings[i].capacity = bound;
                total += bound;
            }
            auto arena = temporary_arena(total);
            Byte *next = arena.get();
            for (size_t i = start; i < end; ++i) {
                auto &list = idx->postings[i];
                list.arena = arena;
                list.data = next;
                next += list.capacity;
            }
        }
        auto result = PyCapsule_New(idx.get(), capsule, destroy_index);
        if (result)
            idx.release();
        return result;
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
PyObject *scan(PyObject *, PyObject *args) {
    PyObject *obj, *a, *b, *rows;
    if (!PyArg_ParseTuple(args, "OOOO", &obj, &a, &b, &rows))
        return nullptr;
    auto idx = static_cast<const Index *>(PyCapsule_GetPointer(obj, capsule));
    if (!idx)
        return nullptr;
    auto plain = static_cast<const Book *>(PyCapsule_GetPointer(a, name));
    if (!plain)
        return nullptr;
    auto paired = static_cast<const Book *>(PyCapsule_GetPointer(b, name));
    if (!paired)
        return nullptr;
    try {
        check(PyTuple_Check(rows));
        std::vector<std::pair<const Byte *, size_t>> parts;
        for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(rows); ++i) {
            auto s = PyTuple_GET_ITEM(rows, i);
            check(PyBytes_Check(s));
            parts.emplace_back(reinterpret_cast<const Byte *>(PyBytes_AS_STRING(s)),
                               PyBytes_GET_SIZE(s));
        }
        Buffer raw;
        std::vector<U> hits;
        hits.reserve(parts.size() * 480);
        auto saved = PyEval_SaveThread();
        try {
            for (auto part : parts)
                idx->block(*plain, *paired, part.first, part.second, raw, hits);
        } catch (...) {
            PyEval_RestoreThread(saved);
            throw;
        }
        PyEval_RestoreThread(saved);
        return PyBytes_FromStringAndSize(reinterpret_cast<char *>(hits.data()),
                                         hits.size() * sizeof(U));
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
PyObject *append(PyObject *, PyObject *args) {
    PyObject *obj;
    const Byte *p;
    Py_ssize_t n;
    if (!PyArg_ParseTuple(args, "Oy#", &obj, &p, &n))
        return nullptr;
    auto idx = static_cast<Index *>(PyCapsule_GetPointer(obj, capsule));
    if (!idx)
        return nullptr;
    try {
        check(!idx->frozen && n % sizeof(U) == 0);
        for (Py_ssize_t i = 0; i < n; i += sizeof(U)) {
            U id;
            std::memcpy(&id, p + i, sizeof(id));
            if (!id) {
                check(idx->sid < UINT32_MAX);
                ++idx->sid;
            } else {
                check(id <= idx->postings.size());
                idx->postings[id - 1].add(idx->sid);
            }
        }
        return PyLong_FromUnsignedLong(idx->sid);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
PyObject *finish(PyObject *, PyObject *args) {
    PyObject *obj, *model;
    U id, count;
    if (!PyArg_ParseTuple(args, "OOII", &obj, &model, &id, &count))
        return nullptr;
    auto idx = static_cast<Index *>(PyCapsule_GetPointer(obj, capsule));
    if (!idx)
        return nullptr;
    auto g = static_cast<const Gaps *>(PyCapsule_GetPointer(model, gap_name));
    if (!g)
        return nullptr;
    try {
        check(id < idx->postings.size());
        idx->frozen = true;
        // Transfer ownership before releasing the GIL so independent
        // posting lists can be encoded in parallel.
        Posting list = std::move(idx->postings[id]);
        idx->postings[id] = Posting{};
        Buffer packed;
        auto saved = PyEval_SaveThread();
        try {
            packed = list.pack(*g, count);
        } catch (...) {
            PyEval_RestoreThread(saved);
            throw;
        }
        PyEval_RestoreThread(saved);
        return PyBytes_FromStringAndSize(reinterpret_cast<char *>(packed.data()), packed.size());
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
// Find whole script runs in up to 32 newline-delimited UTF-16LE sentences.
// Reuse the exact tokenizer that certified the posting lists at build time.
PyObject *row_mask(PyObject *, PyObject *args) {
    PyObject *keys;
    const Byte *p;
    Py_ssize_t n;
    if (!PyArg_ParseTuple(args, "O!y#", &PyTuple_Type, &keys, &p, &n))
        return nullptr;
    try {
        check(n % 2 == 0 && PyTuple_GET_SIZE(keys) > 0);
        U mask = UINT32_MAX;
        for (Py_ssize_t k = 0; k < PyTuple_GET_SIZE(keys) && mask; ++k) {
            auto key = PyTuple_GET_ITEM(keys, k);
            check(PyBytes_Check(key));
            auto term = reinterpret_cast<const Byte *>(PyBytes_AS_STRING(key));
            auto size = PyBytes_GET_SIZE(key);
            check(size >= 2 && size % 2 == 0);
            U found = 0, bit = 1;
            U first = word(term);
            int type = Index::family(first);
            check(type);
            for (Py_ssize_t i = 0; i < n; i += 2) {
                U c = word(p + i);
                if (c == 10) {
                    bit <<= 1;
                    check(bit);
                } else if (c == first && (mask & bit) && i <= n - size &&
                           (!i || Index::family(word(p + i - 2)) != type) &&
                           (i + size == n || Index::family(word(p + i + size)) != type) &&
                           std::memcmp(p + i, term, size) == 0) {
                    found |= bit;
                }
            }
            mask &= found;
        }
        return PyLong_FromUnsignedLong(mask);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
// Build a v8 posting from decoded, native-order v6 chunks. Preserve early
// hits verbatim, then keep the distinct groups that contain later hits.
PyObject *group_posting(PyObject *, PyObject *args) {
    PyObject *model, *chunks;
    U shift, cutoff;
    if (!PyArg_ParseTuple(args, "OO!II", &model, &PyTuple_Type, &chunks, &shift, &cutoff))
        return nullptr;
    auto gaps = static_cast<const Gaps *>(PyCapsule_GetPointer(model, gap_name));
    if (!gaps)
        return nullptr;
    try {
        check(shift >= 1 && shift <= 8 && cutoff % (1u << shift) == 0);
        Posting head, tail;
        Buffer a, b;
        // Scratch grows with the portion being built, never the corpus.
        auto append = [](Posting &list, Buffer &bytes, U value) {
            if (list.used + 5 > bytes.size()) {
                bytes.resize(std::max(size_t(128), bytes.size() * 2));
                list.data = bytes.data();
                list.capacity = bytes.size();
            }
            list.add(value);
        };
        U last = 0;
        for (Py_ssize_t i = 0; i < PyTuple_GET_SIZE(chunks); ++i) {
            auto part = PyTuple_GET_ITEM(chunks, i);
            check(PyBytes_Check(part));
            auto p = PyBytes_AS_STRING(part);
            auto n = PyBytes_GET_SIZE(part);
            check(n > 0 && n <= 4096 * 4 && n % 4 == 0);
            for (Py_ssize_t j = 0; j < n; j += 4) {
                U sid;
                std::memcpy(&sid, p + j, sizeof(sid));
                check((!i && !j) || sid > last);
                last = sid;
                if (head.count < 96 && sid >= cutoff) {
                    check(sid <= UINT32_MAX - (1u << shift));
                    cutoff = ((sid >> shift) + 1) << shift;
                }
                if (sid < cutoff)
                    append(head, a, sid);
                else
                    append(tail, b, sid >> shift);
            }
        }
        auto prefix = head.pack(*gaps, head.count);
        if (!tail.count)
            return PyBytes_FromStringAndSize(reinterpret_cast<char *>(prefix.data()), prefix.size());
        auto suffix = tail.pack(*gaps, tail.count);
        Buffer out{2, Byte(shift)};
        put16(out, cutoff);
        put16(out, cutoff >> 16);
        put16(out, prefix.size());
        put16(out, prefix.size() >> 16);
        out.insert(out.end(), prefix.begin(), prefix.end());
        out.insert(out.end(), suffix.begin(), suffix.end());
        return PyBytes_FromStringAndSize(reinterpret_cast<char *>(out.data()), out.size());
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
} // namespace resident
