# Ответственный - DieQQX. Проверка процентов, пороги и модель предупреждения.
# Пороговые значения, результаты замеров ресурсов и предупреждения.

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from server_monitor.models.exceptions import ValidationError

ResourceName = Literal["CPU", "RAM"]


def validate_percentage(value: int) -> None:
    # Проверить, что значение является целым процентом от 0 до 100.
    if type(value) is not int or not 0 <= value <= 100:
        raise ValidationError("Процент должен быть целым числом от 0 до 100.")


@dataclass(frozen=True)
class ThresholdConfig:
    # Пороги загрузки CPU и RAM для новых замеров.

    cpu: int = 80
    ram: int = 85

    def __post_init__(self) -> None:
        validate_percentage(self.cpu)
        validate_percentage(self.ram)


@dataclass(frozen=True)
class ResourceReading:
    # Загрузка и порог, действовавший на момент замера.

    load: int
    threshold: int

    def __post_init__(self) -> None:
        validate_percentage(self.load)
        validate_percentage(self.threshold)

    @property
    def exceeded(self) -> bool:
        # Сообщить, была ли загрузка выше порога.
        return self.load > self.threshold


@dataclass(frozen=True)
class Alert:
    # Запись о превышении порога конкретного ресурса сервера.

    server_name: str
    timestamp: datetime
    resource: ResourceName
    reading: ResourceReading

    def __post_init__(self) -> None:
        if not isinstance(self.server_name, str) or not self.server_name.strip():
            raise ValidationError("В предупреждении должно быть указано имя сервера.")
        if self.resource not in ("CPU", "RAM") or not self.reading.exceeded:
            raise ValidationError("Некорректная запись о превышении порога.")
        if self.timestamp.utcoffset() is None:
            raise ValidationError("Метка времени должна содержать часовой пояс.")
