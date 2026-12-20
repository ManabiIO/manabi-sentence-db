// V9 additional citations. Within 128 sentences, nearby lists often
// begin with the same work and advance one ordinal at a time. Decode back
// to the ordinary v3 directory and varints, preserving their order.
namespace citations {
constexpr U slots = 128, max_pairs = 65536;
struct Pair {
    U work, ordinal;
};
struct Event {
    U context, value;
};
U delta(U a, U b) {
    check(a <= INT32_MAX && b <= INT32_MAX);
    return a >= b ? 2 * (a - b) : 2 * (b - a) - 1;
}
U undo(U d, U b) {
    int64_t value = int64_t(b) + (d & 1 ? -int64_t(d / 2) - 1 : int64_t(d / 2));
    check(value >= 0 && value <= INT32_MAX);
    return U(value);
}
U group(U size) { return size <= 1 ? 0 : size <= 8 ? 1 : 2; }
template <bool training> PyObject *pack(const Gaps &model, const Byte *p, size_t n) {
    check(n >= slots * 4);
    const Byte *q = p + slots * 4;
    std::vector<Pair> previous, current;
    std::vector<Event> events;
    U total = 0, last_count = 0;
    for (U i = 0; i < slots; ++i) {
        U size = word(p + i * 4) | (word(p + i * 4 + 2) << 16);
        check(size <= size_t(p + n - q));
        const Byte *end = q + size;
        auto number = [&]() {
            U v = 0;
            for (U shift = 0;; shift += 7) {
                check(q < end && (shift < 28 || (shift == 28 && *q < 8)));
                U b = *q++;
                v |= (b & 127) << shift;
                if (b < 128)
                    return v;
            }
        };
        current.clear();
        U work = 0;
        while (q < end) {
            if (++total > max_pairs)
                Py_RETURN_NONE;
            U gap = number(), ordinal = number();
            check(work <= INT32_MAX - gap);
            work += gap;
            current.push_back({work, ordinal});
        }
        U count = current.size(), base = 4 + 5 * group(count);
        events.push_back({last_count ? 1u + group(last_count) : 0u, count});
        last_count = count;
        if (!count)
            continue;
        for (U j = 0; j < count; ++j) {
            auto a = current[j];
            bool same = j < previous.size() && previous[j].work == a.work;
            U w = j ? a.work - current[j - 1].work
                    : delta(a.work, previous.empty() ? 0 : previous[0].work);
            events.push_back({base + (j ? 1u : 0u), w});
            events.push_back({base + (same ? 2u
                                      : j  ? 3u
                                           : 4u),
                              same ? delta(a.ordinal, previous[j].ordinal) : a.ordinal});
        }
        previous.swap(current);
    }
    check(q == p + n);
    if constexpr (training) {
        std::vector<Byte> out;
        for (auto e : events) {
            out.push_back(e.context);
            out.push_back(31 - __builtin_clz(e.value + 1));
        }
        return PyBytes_FromStringAndSize((char *)out.data(), out.size());
    }
    Writer writer(model);
    for (auto it = events.rbegin(); it != events.rend(); ++it)
        writer.number(it->context, it->value);
    return writer.finish();
}
PyObject *unpack(const Gaps &model, const Byte *p, size_t n) {
    Reader reader(model, p, n);
    std::vector<Byte> out(slots * 4);
    std::vector<Pair> previous, current;
    auto append = [&](U v) {
        while (v >= 128) {
            out.push_back(128 | (v & 127));
            v >>= 7;
        }
        out.push_back(v);
    };
    U total = 0, last_count = 0;
    for (U i = 0; i < slots; ++i) {
        U count = reader.number(last_count ? 1 + group(last_count) : 0);
        last_count = count;
        if (!count)
            continue;
        check(count <= max_pairs - total);
        total += count;
        U base = 4 + 5 * group(count), work = 0;
        size_t start = out.size();
        current.clear();
        for (U j = 0; j < count; ++j) {
            U w = reader.number(base + (j ? 1 : 0));
            if (!j)
                w = undo(w, previous.empty() ? 0 : previous[0].work);
            check(w <= INT32_MAX - work);
            work += w;
            bool same = j < previous.size() && previous[j].work == work;
            U ord = reader.number(base + (same ? 2 : j ? 3 : 4));
            if (same)
                ord = undo(ord, previous[j].ordinal);
            check(ord <= INT32_MAX);
            append(w);
            append(ord);
            current.push_back({work, ord});
        }
        previous.swap(current);
        for (U j = 0; j < 4; ++j)
            out[4 * i + j] = (out.size() - start) >> (8 * j);
    }
    reader.finish();
    return PyBytes_FromStringAndSize((char *)out.data(), out.size());
}
} // namespace citations
