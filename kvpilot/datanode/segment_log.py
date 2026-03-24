import struct
import hashlib
import orjson
from pathlib import Path
from typing import Optional, Tuple
from kvpilot.common.models import ValueMeta

MAGIC = b"KVSEG"
VERSION = 1


class SegmentRecord:
    def __init__(
        self,
        meta: ValueMeta,
        blob: bytes,
        segment_id: int = 0,
        offset: int = 0,
        record_len: int = 0,
    ):
        self.meta = meta
        self.blob = blob
        self.segment_id = segment_id
        self.offset = offset
        self.record_len = record_len


class SegmentLog:
    def __init__(self, segment_dir: str, segment_size_bytes: int = 268435456):
        self.segment_dir = Path(segment_dir)
        self.segment_dir.mkdir(parents=True, exist_ok=True)
        self.segment_size_bytes = segment_size_bytes
        self.current_segment_id = 0
        self.current_file: Optional[object] = None
        self.current_offset = 0
        self.total_disk_bytes_written = 0
        self._init_segment()

    def _init_segment(self):
        existing = sorted(self.segment_dir.glob("segment-*.log"))
        if existing:
            last = existing[-1]
            seg_id = int(last.stem.split("-")[1])
            self.current_segment_id = seg_id
            self.current_file = open(last, "ab")
            self.current_offset = last.stat().st_size
        else:
            self._rotate_segment()

    def _rotate_segment(self):
        if self.current_file:
            self.current_file.close()
        self.current_segment_id += 1
        seg_path = self.segment_dir / f"segment-{self.current_segment_id:06d}.log"
        self.current_file = open(seg_path, "ab")
        self.current_offset = 0

    def append(self, meta: ValueMeta, blob: bytes) -> Tuple[int, int, int]:
        if self.current_offset >= self.segment_size_bytes:
            self._rotate_segment()

        header_data = orjson.dumps(meta.model_dump())
        flags = 0
        header_len = len(header_data)
        blob_len = len(blob)

        record_data = bytearray()
        record_data.extend(MAGIC)
        record_data.append(VERSION)
        record_data.append(flags)
        record_data.extend(struct.pack("<I", header_len))
        record_data.extend(struct.pack("<Q", blob_len))
        record_data.extend(header_data)
        record_data.extend(blob)

        crc = hashlib.md5(record_data).digest()[:4]
        record_data.extend(crc)

        record_len = len(record_data)
        segment_id = self.current_segment_id
        offset = self.current_offset

        self.current_file.write(record_data)
        self.current_file.flush()
        self.current_offset += record_len
        self.total_disk_bytes_written += record_len

        return segment_id, offset, record_len

    def read(self, segment_id: int, offset: int) -> Optional[SegmentRecord]:
        seg_path = self.segment_dir / f"segment-{segment_id:06d}.log"
        if not seg_path.exists():
            return None

        with open(seg_path, "rb") as f:
            f.seek(offset)

            magic = f.read(5)
            if magic != MAGIC:
                return None

            version = f.read(1)[0]
            flags = f.read(1)[0]
            header_len = struct.unpack("<I", f.read(4))[0]
            blob_len = struct.unpack("<Q", f.read(8))[0]

            header_data = f.read(header_len)
            blob = f.read(blob_len)
            crc_stored = f.read(4)

            record_len = 5 + 1 + 1 + 4 + 8 + header_len + blob_len + 4

            meta_dict = orjson.loads(header_data)
            meta = ValueMeta(**meta_dict)

            return SegmentRecord(meta, blob, segment_id, offset, record_len)

    def iterate_all(self):
        for seg_file in sorted(self.segment_dir.glob("segment-*.log")):
            seg_id = int(seg_file.stem.split("-")[1])
            offset = 0
            with open(seg_file, "rb") as f:
                while True:
                    pos = f.tell()
                    magic = f.read(5)
                    if len(magic) < 5:
                        break
                    if magic != MAGIC:
                        break

                    version = f.read(1)[0]
                    flags = f.read(1)[0]
                    header_len = struct.unpack("<I", f.read(4))[0]
                    blob_len = struct.unpack("<Q", f.read(8))[0]

                    header_data = f.read(header_len)
                    blob = f.read(blob_len)
                    crc = f.read(4)

                    record_len = 5 + 1 + 1 + 4 + 8 + header_len + blob_len + 4

                    try:
                        meta_dict = orjson.loads(header_data)
                        meta = ValueMeta(**meta_dict)
                        yield SegmentRecord(meta, blob, seg_id, pos, record_len)
                    except Exception:
                        break

    def close(self):
        if self.current_file:
            self.current_file.close()
