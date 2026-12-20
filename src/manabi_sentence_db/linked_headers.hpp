// In a contiguous run, the previous row's next flag implies both the
// work and the ordinal. Encode only the remaining flags in that case.
// Otherwise combine the work boundary with the four unpredictable flags.
namespace linked {
template <bool train>
PyObject *pack(const Gaps &model, const Byte *p, size_t n) {
    check(n >= 2 && p[0] < 6);
    if (p[1] != 32)
        Py_RETURN_NONE;
    check(n >= 140);
    const U base = 5 * *p++;
    --n;
    if (word(p + 4) || word(p + 6) || p[8])
        Py_RETURN_NONE;
    const Byte *ord = p + 73;
    check(!ord[0] || n >= 363);
    const Byte *work = ord + 1 + (ord[0] ? 256 : 32);
    check(size_t(work - p) < n && size_t(work - p) + 1 + (work[0] ? 256 : 32) == n);
    Writer w(model);
    std::vector<Byte> events;
    auto emit = [&](U ctx, U value, bool number) {
        if constexpr (train) {
            events.push_back(ctx);
            events.push_back(number ? 31 - __builtin_clz(value + 1) : value);
        } else if (number)
            w.number(ctx, value);
        else
            w.symbol(ctx, value);
    };
    for (U i = 32; i-- > 0;) {
        U current = read_column(work, i), offset = read_column(ord, i);
        U flags = p[41 + i], src = p[9 + i];
        if (current == UINT32_MAX || offset == UINT32_MAX || flags >= 32)
            Py_RETURN_NONE;
        if (!i) {
            if (current)
                Py_RETURN_NONE;
            emit(base + 4, offset, true);
            emit(31, flags, false);
            break;
        }
        U last = read_column(work, i - 1), prev = read_column(ord, i - 1);
        bool linked = p[40 + i] & 2;
        if (current < last || (flags & 1) != linked || (current == last && src != p[8 + i]))
            Py_RETURN_NONE;
        if (linked) {
            if (current != last || offset != prev + 1)
                Py_RETURN_NONE;
        } else if (current == last) {
            if (offset <= prev)
                Py_RETURN_NONE;
            emit(base + 3, offset - prev - 1, true);
        } else {
            emit(base + 4, offset, true);
            emit(30, (src - p[8 + i]) & 255, true);
            emit(base + 2, current - last - 1, true);
        }
        emit(base + linked, (flags >> 1) | (current != last ? 16 : 0), false);
    }
    if constexpr (train)
        return PyBytes_FromStringAndSize((char *)events.data(), events.size());
    return w.finish();
}
PyObject *unpack(const Gaps &model, const Byte *p, size_t n) {
    check(n >= 9 && p[4] < 6);
    U base = 5 * p[4], works[32]{}, ord[32];
    Reader r(model, p + 5, n - 5);
    Header out{};
    out[0] = 32;
    std::copy_n(p + 1, 3, out + 1);
    out[9] = p[0];
    out[41] = r.symbol(31);
    ord[0] = r.number(base + 4);
    // UINT32_MAX denotes a wide-column fallback in read_column. A
    // reconstructed gap must leave room for the implicit increment.
    for (U i = 1; i < 32; ++i) {
        U linked = (out[40 + i] >> 1) & 1;
        U symbol = r.symbol(base + linked);
        out[41 + i] = ((symbol & 15) << 1) | linked;
        works[i] = works[i - 1];
        out[9 + i] = out[8 + i];
        if (symbol >= 16) {
            U gap = r.number(base + 2), change = r.number(30);
            check(!linked && gap < UINT32_MAX - 1 - works[i] && change < 256);
            works[i] += gap + 1;
            out[9 + i] += change;
            ord[i] = r.number(base + 4);
        } else {
            U gap = linked ? 0 : r.number(base + 3);
            check(gap < UINT32_MAX - 1 - ord[i - 1]);
            ord[i] = ord[i - 1] + gap + 1;
        }
    }
    r.finish();
    return finish_header(out, ord, works);
}
} // namespace linked
