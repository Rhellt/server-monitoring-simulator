# Ответственный - DieQQX. Исключения для валидации, поиска и хранения.
# Ошибки предметной области и хранения данных.


class MonitorError(Exception):
    # Базовая ошибка приложения.
    pass


class ValidationError(MonitorError):
    # Некорректные данные.
    pass


class ServerNotFoundError(MonitorError):
    # Сервер с указанным именем отсутствует.
    pass


class DuplicateServerError(MonitorError):
    # Сервер с таким именем уже зарегистрирован.
    pass


class StorageError(MonitorError):
    # Не удалось прочитать или сохранить данные.
    pass
