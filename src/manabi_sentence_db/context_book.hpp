// Each context codes a range of equiprobable phrases, followed by the
// fixed-width rank within that range. All contexts share the expansions.
struct ContextBook {
    static constexpr U prefix_bits = 8, stride = 1 << prefix_bits;
    struct Slot {
        U first : 22;
        U width : 4;
        U bits : 6;
    };
    static_assert(sizeof(Slot) == 4);
    std::vector<Slot> slots;
    std::vector<Byte> classes;
    std::vector<Code> codes;

    void build(const Byte *lens, const std::vector<U> &widths, bool encoder) {
        const U n = widths.size();
        slots.resize(16 * stride);
        if (encoder)
            codes.resize(16 * n);
        for (U ctx = 0; ctx < 16; ++ctx, lens += n) {
            U count[18]{}, next[18]{};
            for (U i = 0; i < n; ++i) {
                check(lens[i] && lens[i] <= 17 && lens[i] + widths[i] <= 32);
                ++count[lens[i]];
            }
            for (U bits = 1; bits <= 17; ++bits)
                next[bits] = (next[bits - 1] + count[bits - 1]) * 2;
            check(next[17] + count[17] == 1u << 17);
            // Canonical order allows all long codes with a common prefix
            // to use one secondary table sized to its longest code.
            U first = 0;
            for (U bits = 1; bits <= 17; ++bits) {
                for (U i = 0; i < n; ++i) {
                    if (lens[i] != bits)
                        continue;
                    U v = next[bits]++;
                    if (encoder)
                        codes[i * 16 + ctx] = {v, bits, 0};
                    if (bits > prefix_bits) {
                        auto &s = slots[ctx * stride + (v >> (bits - prefix_bits))];
                        s.width = bits - prefix_bits;
                    }
                }
            }
            for (U i = ctx * stride; i < (ctx + 1) * stride; ++i) {
                U extra = slots[i].width;
                if (extra) {
                    slots[i].first = slots.size();
                    slots.resize(slots.size() + (1u << extra));
                }
            }
            for (U bits = 1; bits <= 17; ++bits)
                next[bits] -= count[bits];
            for (U i = 0; i < n; ++i) {
                U bits = lens[i], v = next[bits]++, pos, span;
                if (bits <= prefix_bits) {
                    span = 1u << (prefix_bits - bits);
                    pos = ctx * stride + v * span;
                } else {
                    Slot s = slots[ctx * stride + (v >> (bits - prefix_bits))];
                    span = 1u << (s.width + prefix_bits - bits);
                    pos = s.first + ((v * span) & ((1u << s.width) - 1));
                }
                check(pos + span <= slots.size());
                std::fill_n(slots.begin() + pos, span, Slot{first, widths[i], bits + widths[i]});
                first += 1u << widths[i];
            }
        }
    }
    Code resolve(Code c, U ctx) const {
        auto head = codes[(c.id - 1) * 16 + ctx];
        return {(head.value << c.bits) | c.value, head.bits + c.bits, c.id};
    }
};
