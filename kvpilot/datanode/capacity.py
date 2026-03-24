class CapacityManager:
    def __init__(
        self,
        max_bytes: int,
        high_watermark_ratio: float = 0.95,
        low_watermark_ratio: float = 0.90,
    ):
        self.max_bytes = max_bytes
        self.high_watermark_ratio = high_watermark_ratio
        self.low_watermark_ratio = low_watermark_ratio
        self.current_bytes = 0

    def add_bytes(self, num_bytes: int):
        self.current_bytes += num_bytes

    def remove_bytes(self, num_bytes: int):
        self.current_bytes = max(0, self.current_bytes - num_bytes)

    def is_over_high_watermark(self) -> bool:
        return self.current_bytes > (self.max_bytes * self.high_watermark_ratio)

    def is_under_low_watermark(self) -> bool:
        return self.current_bytes <= (self.max_bytes * self.low_watermark_ratio)

    def needs_eviction(self) -> bool:
        return self.is_over_high_watermark()

    def get_usage_ratio(self) -> float:
        if self.max_bytes == 0:
            return 0.0
        return self.current_bytes / self.max_bytes
