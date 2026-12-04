# Ответственный - DieQQX. Типы серверов, профили нагрузки и фабрика.
# Серверы с разными профилями нагрузки и фабрика их создания.

from abc import ABC, abstractmethod
from datetime import datetime
from random import Random
from typing import ClassVar, Self

from server_monitor.models.alert import (
    Alert,
    ResourceName,
    ResourceReading,
    ThresholdConfig,
)
from server_monitor.models.exceptions import ValidationError

DEFAULT_THRESHOLDS = ThresholdConfig()


class Measurement:
    # Снимок загрузки CPU и RAM в одном такте симуляции.

    def __init__(
        self, timestamp: datetime, cpu: ResourceReading, ram: ResourceReading
    ) -> None:
        if timestamp.utcoffset() is None:
            raise ValidationError("Метка времени должна содержать часовой пояс.")
        self._timestamp = timestamp
        self._cpu = cpu
        self._ram = ram

    @property
    def timestamp(self) -> datetime:
        return self._timestamp

    @property
    def cpu(self) -> ResourceReading:
        return self._cpu

    @property
    def ram(self) -> ResourceReading:
        return self._ram

    @property
    def resources(self) -> tuple[tuple[ResourceName, ResourceReading], ...]:
        # Вернуть замеры вместе с названиями ресурсов.
        return (("CPU", self.cpu), ("RAM", self.ram))

    def alerts_for(self, server_name: str) -> tuple[Alert, ...]:
        # Сформировать предупреждения по ресурсам с превышенным порогом.
        return tuple(
            Alert(server_name, self.timestamp, resource, reading)
            for resource, reading in self.resources
            if reading.exceeded
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Measurement):
            return NotImplemented
        return (self.timestamp, self.cpu, self.ram) == (
            other.timestamp,
            other.cpu,
            other.ram,
        )


class BaseServer(ABC):
    # Характеристики сервера, настройки мониторинга и история замеров.

    kind: ClassVar[str]

    def __init__(
        self,
        name: str,
        cpu_cores: int,
        ram_gb: int,
        thresholds: ThresholdConfig = DEFAULT_THRESHOLDS,
        history: tuple[Measurement, ...] = (),
    ) -> None:
        if not isinstance(name, str) or not name.isprintable():
            raise ValidationError("Имя сервера должно состоять из печатных символов.")
        name = name.strip()
        if not 1 <= len(name) <= 40:
            raise ValidationError("Имя сервера должно содержать от 1 до 40 символов.")
        if type(cpu_cores) is not int or cpu_cores < 1:
            raise ValidationError("Число ядер CPU должно быть положительным целым.")
        if type(ram_gb) is not int or ram_gb < 1:
            raise ValidationError("Объём RAM должен быть положительным целым числом.")
        self._name = name
        self._cpu_cores = cpu_cores
        self._ram_gb = ram_gb
        self._thresholds = thresholds
        self._history = history

    @property
    def name(self) -> str:
        return self._name

    @property
    def cpu_cores(self) -> int:
        return self._cpu_cores

    @property
    def ram_gb(self) -> int:
        return self._ram_gb

    @property
    def thresholds(self) -> ThresholdConfig:
        return self._thresholds

    @property
    def history(self) -> tuple[Measurement, ...]:
        return self._history

    @property
    def latest(self) -> Measurement | None:
        # Вернуть последний замер при его наличии.
        return self.history[-1] if self.history else None

    def with_thresholds(self, thresholds: ThresholdConfig) -> Self:
        # Создать копию сервера с новыми порогами.
        return type(self)(
            self.name, self.cpu_cores, self.ram_gb, thresholds, self.history
        )

    def with_hardware(self, cpu_cores: int, ram_gb: int) -> Self:
        # Создать копию сервера с обновлёнными характеристиками.
        return type(self)(self.name, cpu_cores, ram_gb, self.thresholds, self.history)

    def with_measurement(self, sample: Measurement) -> Self:
        # Создать копию сервера с новым замером в истории.
        return type(self)(
            self.name,
            self.cpu_cores,
            self.ram_gb,
            self.thresholds,
            (*self.history, sample),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BaseServer):
            return NotImplemented
        return (
            type(self) is type(other)
            and self.name == other.name
            and self.cpu_cores == other.cpu_cores
            and self.ram_gb == other.ram_gb
            and self.thresholds == other.thresholds
            and self.history == other.history
        )

    @abstractmethod
    def simulate_load(self, random_source: Random) -> tuple[int, int]:
        # Сгенерировать проценты загрузки CPU и RAM.
        pass

    def _vary_ram(self, random_source: Random, initial: int, step: int) -> int:
        latest = self.latest
        previous = latest.ram.load if latest else initial
        return min(100, max(0, previous + random_source.randint(-step, step)))


class WebServer(BaseServer):
    # Веб-сервер с быстрыми изменениями CPU и плавной загрузкой RAM.

    kind = "web"

    def simulate_load(self, random_source: Random) -> tuple[int, int]:
        # Сымитировать нагрузку от потока веб-запросов.
        return random_source.randint(0, 100), self._vary_ram(random_source, 50, 12)


class DatabaseServer(BaseServer):
    # Сервер базы данных с повышенным потреблением памяти.

    kind = "database"

    def simulate_load(self, random_source: Random) -> tuple[int, int]:
        # Сымитировать выполнение запросов и изменение размера кэша.
        return random_source.randint(15, 85), self._vary_ram(random_source, 78, 8)


class ComputeServer(BaseServer):
    # Вычислительный сервер с повышенной загрузкой процессора.

    kind = "compute"

    def simulate_load(self, random_source: Random) -> tuple[int, int]:
        # Сымитировать работу вычислительных задач.
        return random_source.randint(65, 100), self._vary_ram(random_source, 55, 18)


class ServerFactory:
    # Создаёт сервер нужного типа для меню и при загрузке из файла.

    _types: ClassVar[dict[str, type[BaseServer]]] = {
        server.kind: server for server in (WebServer, DatabaseServer, ComputeServer)
    }

    @classmethod
    def kinds(cls) -> tuple[str, ...]:
        # Вернуть допустимые идентификаторы типов серверов.
        return tuple(cls._types)

    @classmethod
    def create(
        cls,
        kind: str,
        name: str,
        cpu_cores: int,
        ram_gb: int,
        thresholds: ThresholdConfig = DEFAULT_THRESHOLDS,
        history: tuple[Measurement, ...] = (),
    ) -> BaseServer:
        # Создать сервер указанного типа и проверить характеристики.
        server_type = cls._types.get(kind.strip().lower())
        if server_type is None:
            raise ValidationError(
                f"Допустимые типы серверов: {', '.join(cls.kinds())}."
            )
        return server_type(name, cpu_cores, ram_gb, thresholds, history)
