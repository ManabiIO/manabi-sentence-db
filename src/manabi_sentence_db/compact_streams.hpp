// Small integer streams for v6. The distribution is indexed by field and
// source group for sentence headers, and by list size for rare postings.
// Encoding visits the events in reverse so decoding walks forward.
struct Writer {
    const Gaps &model;
    U state = 65536;
    std::vector<Byte> out;
    explicit Writer(const Gaps &m) : model(m), out(4) {}
    void emit(U start, U freq, U bits) {
        if (!bits)
            return;
        if ((state >> (32 - bits)) >= freq) {
            put16(out, state);
            state >>= 16;
        }
        state = ((state / freq) << bits) + state % freq + start;
    }
    void symbol(U ctx, U s) {
        check(ctx < 32 && s < 32);
        auto r = model.ranges[ctx][s];
        emit(r.start, r.freq, 12);
    }
    void number(U ctx, U value) {
        check(value < UINT32_MAX);
        ++value;
        U k = 31 - __builtin_clz(value), lo = value ^ (1u << k);
        if (k > 16)
            emit(lo >> 16, 1, k - 16);
        emit(lo & 65535, 1, std::min(k, 16u));
        symbol(ctx, k);
    }
    PyObject *finish() {
        for (U i = 0; i < 4; ++i)
            out[i] = state >> (i * 8);
        return PyBytes_FromStringAndSize((char *)out.data(), out.size());
    }
};
struct Reader {
    const Gaps &model;
    const Byte *p;
    size_t n;
    U state;
    Reader(const Gaps &m, const Byte *data, size_t size) : model(m), p(data), n(size) {
        check(n >= 4 && !(n % 2));
        state = word(p) | (word(p + 2) << 16);
        check(state >= 65536);
    }
    void normalize() {
        if (state < 65536) {
            check(n >= 6);
            n -= 2;
            state = (state << 16) | word(p + n);
        }
    }
    U symbol(U ctx) {
        check(ctx < 32);
        U s = model.lookup[ctx][state & 4095];
        auto r = model.ranges[ctx][s];
        state = r.freq * (state >> 12) + (state & 4095) - r.start;
        normalize();
        return s;
    }
    U bits(U width) {
        U v = state & ((1u << width) - 1);
        state >>= width;
        normalize();
        return v;
    }
    U number(U ctx) {
        U k = symbol(ctx);
        U val = (1u << k) | bits(std::min(k, 16u));
        if (k > 16)
            val |= bits(k - 16) << 16;
        return val - 1;
    }
    void finish() { check(n == 4 && state == 65536); }
};

U read_column(const Byte *col, U i) {
    if (!col[0])
        return col[1 + i];
    const Byte *p = col + 1 + i * 8;
    if (word(p + 4) || word(p + 6))
        return UINT32_MAX; // Retain the wide v5 representation.
    return word(p) | (word(p + 2) << 16);
}
// A fixed prefix followed by two columns, each with a width byte and at
// most 32 little-endian uint64 values. Avoid growing a vector for each hit.
using Header = Byte[73 + 2 * (1 + 32 * 8)];
Byte *write_column(Byte *out, const U (&values)[32]) {
    bool wide = *std::max_element(values, values + 32) > 255;
    *out++ = wide;
    if (wide) {
        for (U v : values) {
            for (U i = 0; i < 4; ++i)
                out[i] = v >> (8 * i);
            std::fill_n(out + 4, 4, 0);
            out += 8;
        }
    } else {
        std::copy_n(values, 32, out);
        out += 32;
    }
    return out;
}
PyObject *finish_header(Header &out, const U (&ord)[32], const U (&works)[32]) {
    auto end = write_column(out + 73, ord);
    end = write_column(end, works);
    return PyBytes_FromStringAndSize((char *)out, end - out);
}
// Only full single-source blocks with monotone IDs use this representation.
// Other blocks stay in the preceding format. Starting a new work resets
// the ordinal predictor. Context flags predict whether a predecessor exists.
PyObject *pack_header(const Gaps &model, const Byte *p, size_t n) {
    if (n < 139 || p[0] != 32 || word(p + 4) || word(p + 6) || p[8])
        Py_RETURN_NONE;
    const Byte *ord = p + 73;
    check(!ord[0] || n >= 363);
    const Byte *work = ord + 1 + (ord[0] ? 256 : 32);
    check(size_t(work - p) < n && size_t(work - p) + 1 + (work[0] ? 256 : 32) == n);
    Writer w(model);
    U ctx = (p[9] % 4) * 4;
    for (U i = 32; i-- > 0;) {
        if (p[9 + i] != p[9] || p[41 + i] >= 32)
            Py_RETURN_NONE;
        U work_id = read_column(work, i), ordinal = read_column(ord, i);
        U last = i ? read_column(work, i - 1) : 0;
        if (work_id == UINT32_MAX || work_id < last || (!i && work_id))
            Py_RETURN_NONE;
        U gap = work_id - last;
        U prev = i && !gap ? read_column(ord, i - 1) : 0;
        if (ordinal < prev || ordinal == UINT32_MAX)
            Py_RETURN_NONE;
        w.symbol(ctx + 3, p[41 + i] ^ (i ? ((p[40 + i] >> 1) & 1) : 0));
        w.number(ctx + 1 + (!i || gap), ordinal - prev);
        if (i)
            w.number(ctx, gap);
    }
    return w.finish();
}
PyObject *unpack_header(const Gaps &model, const Byte *p, size_t n) {
    check(n >= 8);
    Reader r(model, p + 4, n - 4);
    U ctx = (p[0] % 4) * 4, ord[32], work[32];
    Header out{};
    std::fill_n(out + 9, 32, p[0]);
    out[0] = 32;
    std::copy_n(p + 1, 3, out + 1);
    for (U i = 0; i < 32; ++i) {
        U gap = i ? r.number(ctx) : 0;
        U previous = i ? work[i - 1] : 0;
        U base = i && !gap ? ord[i - 1] : 0;
        U delta = r.number(ctx + 1 + (!i || gap));
        check(previous <= UINT32_MAX - gap && base <= UINT32_MAX - delta);
        work[i] = previous + gap;
        ord[i] = base + delta;
        out[41 + i] = r.symbol(ctx + 3) ^ (i ? ((out[40 + i] >> 1) & 1) : 0);
    }
    r.finish();
    return finish_header(out, ord, work);
}

// The input is count, frequencies and concatenated v4 delta-varint lists.
// Lookup can stop immediately after decoding the requested posting.
PyObject *pack_lists(const Gaps &model, const Byte *p, size_t n) {
    check(n > 0 && *p && *p <= 64 && n > *p);
    U count = p[0], values[64 * 128], used = 0;
    for (size_t i = 1 + count; i < n;) {
        U value = 0, shift = 0;
        while (true) {
            check(i < n && (shift < 28 || (shift == 28 && p[i] < 16)));
            Byte b = p[i++];
            value |= U(b & 127) << shift;
            if (b < 128)
                break;
            shift += 7;
        }
        check(used < 64 * 128);
        values[used++] = value;
    }
    Writer w(model);
    for (U i = count; i; --i) {
        U df = p[i];
        check(df && df <= 128 && df <= used);
        U ctx = 17 + 31 - __builtin_clz(df);
        for (U j = df; j-- > 0;) {
            U v = values[--used];
            if (j)
                check(v > 0);
            w.number(j ? ctx + 7 : ctx, v - (j ? 1 : 0));
        }
        w.number(16, df - 1);
    }
    check(!used);
    return w.finish();
}
PyObject *unpack_lists(const Gaps &model, const Byte *p, size_t n) {
    check(n >= 6 && p[0] && p[0] <= 64 && (p[1] == 255 || p[1] < p[0]));
    Reader r(model, p + 2, n - 2);
    U count = p[0], index = p[1];
    std::vector<Byte> out;
    for (U i = 0; i < count; ++i) {
        U df = r.number(16) + 1;
        check(df && df <= 128);
        U ctx = 17 + 31 - __builtin_clz(df);
        bool keep = index == 255 || index == i;
        if (keep)
            out.push_back(df);
        for (U j = 0; j < df; ++j) {
            U v = r.number(j ? ctx + 7 : ctx) + (j ? 1 : 0);
            if (keep) {
                while (v >= 128) {
                    out.push_back(128 | (v & 127));
                    v >>= 7;
                }
                out.push_back(v);
            }
        }
        if (index == i && i + 1 < count)
            return PyBytes_FromStringAndSize((char *)out.data(), out.size());
    }
    r.finish();
    return PyBytes_FromStringAndSize((char *)out.data(), out.size());
}
template <PyObject *(*operation)(const Gaps &, const Byte *, size_t)>
PyObject *stream(PyObject *, PyObject *args) {
    PyObject *model;
    const Byte *p;
    Py_ssize_t size;
    if (!PyArg_ParseTuple(args, "Oy#", &model, &p, &size))
        return nullptr;
    auto g = static_cast<Gaps *>(PyCapsule_GetPointer(model, gap_name));
    if (!g)
        return nullptr;
    try {
        return operation(*g, p, size);
    } catch (const std::exception &ex) {
        return PyErr_Format(PyExc_ValueError, "%s", ex.what());
    }
}
