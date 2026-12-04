# Ответственный - DieQQX. Проверка процентов, пороги и модель предупреждения.
# Пороговые значения, результаты замеров ресурсов и предупреждения.

from datetime import datetime
from typing import Literal

from server_monitor.models.exceptions import ValidationError

ResourceName = Literal["CPU", "RAM"]


def validate_percentage(value: int) -> None:
    # Проверить, что значение является целым процентом от 0 до 100.
    if type(value) is not int or not 0 <= value <= 100:
        raise ValidationError("Процент должен быть целым числом от 0 до 100.")


class ThresholdConfig:
    # Пороги загрузки CPU и RAM для новых замеров.

    def __init__(self, cpu: int = 80, ram: int = 85) -> None:
        validate_percentage(cpu)
        validate_percentage(ram)
        self._cpu = cpu
        self._ram = ram

    @property
    def cpu(self) -> int:
        return self._cpu

    @property
    def ram(self) -> int:
        return self._ram

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ThresholdConfig):
            return NotImplemented
        return (self.cpu, self.ram) == (other.cpu, other.ram)


class ResourceReading:
    # Загрузка и порог, действовавший на момент замера.

    def __init__(self, load: int, threshold: int) -> None:
        validate_percentage(load)
        validate_percentage(threshold)
        self._load = load
        self._threshold = threshold

    @property
    def load(self) -> int:
        return self._load

    @property
    def threshold(self) -> int:
        return self._threshold

    @property
    def exceeded(self) -> bool:
        # Сообщить, была ли загрузка выше порога.
        return self.load > self.threshold

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ResourceReading):
            return NotImplemented
        return (self.load, self.threshold) == (other.load, other.threshold)


class Alert:
    # Запись о превышении порога конкретного ресурса сервера.

    def __init__(
        self,
        server_name: str,
        timestamp: datetime,
        resource: ResourceName,
        reading: ResourceReading,
    ) -> None:
        if not isinstance(server_name, str) or not server_name.strip():
            raise ValidationError("В предупреждении должно быть указано имя сервера.")
        if resource not in ("CPU", "RAM") or not reading.exceeded:
            raise ValidationError("Некорректная запись о превышении порога.")
        if timestamp.utcoffset() is None:
            raise ValidationError("Метка времени должна содержать часовой пояс.")
        self._server_name = server_name
        self._timestamp = timestamp
        self._resource = resource
        self._reading = reading

    @property
    def server_name(self) -> str:
        return self._server_name

    @property
    def timestamp(self) -> datetime:
        return self._timestamp

    @property
    def resource(self) -> ResourceName:
        return self._resource

    @property
    def reading(self) -> ResourceReading:
        return self._reading

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Alert):
            return NotImplemented
        return (
            self.server_name == other.server_name
            and self.timestamp == other.timestamp
            and self.resource == other.resource
            and self.reading == other.reading
        )
