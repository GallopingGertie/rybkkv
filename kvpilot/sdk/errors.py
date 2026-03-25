class KVCacheError(Exception):
    pass


class ControllerUnavailable(KVCacheError):
    pass


class DataNodeUnavailable(KVCacheError):
    pass


class WritebackFailed(KVCacheError):
    pass


class RemoteBlockMissError(KVCacheError):
    pass


class RemotePartialHitError(KVCacheError):
    pass


class RemoteValidationError(KVCacheError):
    pass


class RemoteLoadTimeoutError(KVCacheError):
    pass


class RemoteSaveTimeoutError(KVCacheError):
    pass

