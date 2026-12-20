"""Train and verify context headers for the v10 text stream."""

import struct

from .pack_phrases import distribution
from .serialization import DataError


def _header(decoder, blob):
    size = blob[1]
    if size:
        return decoder.unpack(decoder.model, blob[2 : 2 + size]), 2 + size
    end = 5 + int.from_bytes(blob[3:5], "little")
    return decoder.headers.decompress(blob[5:end], max_output_size=1024), end


def train_headers(reader):
    import _manabi_phrases as codec

    sources = {"kokkai-giji-ja": 1, "kaken-ja": 2, "wikipedia-ja": 3, "wikipedia-talk-ja": 4}
    routing = []
    for key in range(256):
        name = reader.source_id_by_num.get(key, "")
        routing.append(bytes([sources.get(name, 5 if name.startswith("warp-") else 0)]))
    hist = [[0] * 32 for _ in range(32)]
    decoder = reader._dctx_text
    for (blob,) in reader.conn.execute("SELECT zblob FROM text_blocks WHERE block_id%71=1"):
        if blob[0] == 254:
            head, _ = _header(decoder, blob)
            events = codec.header_events(decoder.model, routing[blob[2]] + head)
            if events:
                for ctx, symbol in struct.iter_unpack("BB", events):
                    hist[ctx][symbol] += 1
    return routing, distribution(hist)


def rewrite(decoder, blob, routing, model):
    import _manabi_phrases as codec

    if blob[0] != 254:
        return blob
    head, end = _header(decoder, blob)
    group = routing[blob[2]]
    frame = codec.pack_linked(model, group + head)
    if not frame or len(frame) > 250 or len(frame) + 7 >= end:
        return blob
    packed = blob[2:3] + head[1:4] + group + frame
    if codec.unpack_linked(model, packed) != head:
        raise DataError("Linked header differs")
    return bytes([254, len(packed)]) + packed + blob[end:]
