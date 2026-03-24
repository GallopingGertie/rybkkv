class KVCacheError(Exception):
    pass


class ControllerUnavailable(KVCacheError):
    pass


class DataNodeUnavailable(KVCacheError):
    pass


class WritebackFailed(KVCacheError):
    pass
