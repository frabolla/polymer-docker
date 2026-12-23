"""The success chime is a valid, self-contained WAV."""
import struct

import sound


def test_chime_wav_bytes_is_a_valid_wav():
    raw = sound.chime_wav_bytes()
    assert raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    # declared RIFF size matches the payload
    assert struct.unpack("<I", raw[4:8])[0] == len(raw) - 8
    assert sound.chime_wav_bytes() is raw  # cached
