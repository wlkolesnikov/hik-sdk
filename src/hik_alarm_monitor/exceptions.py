class HikvisionError(RuntimeError):
    pass


class LibraryLayoutError(HikvisionError):
    pass


class SDKCallError(HikvisionError):
    def __init__(self, function_name: str, error_code: int, detail: str = "") -> None:
        message = f"{function_name} failed with HCNetSDK error {error_code}"
        if detail:
            message = f"{message}: {detail}"
        super().__init__(message)
        self.function_name = function_name
        self.error_code = error_code
        self.detail = detail
