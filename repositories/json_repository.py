# Ответственный - Rhellt
# Хранилище данных мониторинга в JSON и перенос старого файла данных

import json
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any

from server_monitor.models.alert import Alert, ResourceReading, ThresholdConfig
from server_monitor.models.exceptions import StorageError, ValidationError
from server_monitor.models.server import BaseServer, Measurement, ServerFactory


# Класс-контейнер: хранит текущие серверы и список предупреждений
class MonitoringState:
    def __init__(
        self,
        servers: tuple[BaseServer, ...] = (),
        alerts: tuple[Alert, ...] = (),
    ) -> None:
        self._servers = servers
        self._alerts = alerts

    @property
    def servers(self) -> tuple[BaseServer, ...]:
        return self._servers

    @property
    def alerts(self) -> tuple[Alert, ...]:
        return self._alerts

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, MonitoringState):
            return NotImplemented
        return self._servers == other._servers and self._alerts == other._alerts

    def __repr__(self) -> str:
        return (
            f"MonitoringState(servers={self._servers!r}, alerts={self._alerts!r})"
        )


# Базовый абстрактный класс хранилища (задаёт методы load и save)
class MonitoringRepository(ABC):
    @abstractmethod
    def load(self) -> MonitoringState:
        pass

    @abstractmethod
    def save(self, state: MonitoringState) -> None:
        pass


# Запись в JSON через временный файл, чтобы при ошибке не сломать основной
def write_json(path: Path, data: object) -> None:
    temp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, ensure_ascii=False)
            file.write("\n")
        temp_path.replace(path)
    except OSError as error:
        raise StorageError(f"Не удалось сохранить {path}: {error}") from error
    finally:
        # Если временный файл остался после ошибки - убираем его
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


# Основной класс хранилища на JSON
class JsonMonitoringRepository(MonitoringRepository):
    def __init__(self, path: Path, legacy_path: Path | None = None) -> None:
        self._path = path
        self._legacy_path = legacy_path

    # Загружаем состояние; если нового файла ещё нет - пробуем перенести старый
    def load(self) -> MonitoringState:
        try:
            return self._read(self._path)
        except FileNotFoundError:
            state = self._load_legacy()
            self.save(state)
            return state

    # Читаем старый файл server_monitor_data.json, если он есть
    def _load_legacy(self) -> MonitoringState:
        if self._legacy_path is not None:
            try:
                return self._read(self._legacy_path, legacy=True)
            except FileNotFoundError:
                pass
        return MonitoringState()

    # Чтение JSON-файла и сборка объектов серверов и предупреждений
    @staticmethod
    def _read(path: Path, *, legacy: bool = False) -> MonitoringState:
        try:
            with open(path, encoding="utf-8") as file:
                data = json.load(file)

            if not isinstance(data, dict):
                raise TypeError("Корневой элемент JSON должен быть словарём.")

            # Если переносим старый формат (там был только один сервер)
            if legacy:
                legacy_data = dict(data)
                legacy_data["kind"] = "web"
                legacy_data["name"] = "server-1"
                legacy_data["cpu_cores"] = 4
                legacy_data["ram_gb"] = 8

                server = _read_server(legacy_data)
                legacy_alerts: list[Alert] = []
                for sample in server.history:
                    for alert in sample.alerts_for(server.name):
                        legacy_alerts.append(alert)

                return MonitoringState((server,), tuple(legacy_alerts))

            # Читаем список серверов и проверяем, чтобы имена не повторялись
            raw_servers = _require_list(data["servers"])
            servers: list[BaseServer] = []
            seen_names: set[str] = set()

            for item in raw_servers:
                if not isinstance(item, dict):
                    raise TypeError("Запись сервера должна быть словарём.")
                server = _read_server(item)
                name_key = server.name.lower()
                if name_key in seen_names:
                    raise ValidationError("Имена серверов в хранилище повторяются.")
                seen_names.add(name_key)
                servers.append(server)

            # Читаем список предупреждений
            raw_alerts = _require_list(data["alerts"])
            alerts: list[Alert] = []

            for item in raw_alerts:
                if not isinstance(item, dict):
                    raise TypeError("Запись предупреждения должна быть словарём.")
                reading_data = item["reading"]
                if not isinstance(reading_data, dict):
                    raise TypeError("Поле reading должно быть словарём.")
                alert = Alert(
                    item["server_name"],
                    datetime.fromisoformat(item["timestamp"]),
                    item["resource"],
                    ResourceReading(**reading_data),
                )
                alerts.append(alert)

            return MonitoringState(tuple(servers), tuple(alerts))

        except FileNotFoundError:
            raise
        except OSError as error:
            raise StorageError(f"Не удалось прочитать {path}: {error}") from error
        except (
            KeyError,
            TypeError,
            ValueError,
            RecursionError,
            ValidationError,
        ) as error:
            raise StorageError(f"Некорректные данные в {path}: {error}") from error

    # Переводим состояние в словари и сохраняем в JSON
    def save(self, state: MonitoringState) -> None:
        servers_data: list[dict[str, Any]] = []
        for server in state.servers:
            servers_data.append(_server_to_dict(server))

        alerts_data: list[dict[str, Any]] = []
        for alert in state.alerts:
            alerts_data.append(_alert_to_dict(alert))

        payload = {
            "servers": servers_data,
            "alerts": alerts_data,
        }
        write_json(self._path, payload)


# Вспомогательные функции для чтения и подготовки данных к JSON

def _require_list(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise TypeError("Ожидается список записей.")
    return value


# Собираем объект сервера из словаря JSON
def _read_server(data: dict[str, Any]) -> BaseServer:
    thresholds_data = data["thresholds"]
    if not isinstance(thresholds_data, dict):
        raise TypeError("Поле thresholds должно быть словарём.")

    raw_history = _require_list(data["history"])
    history: list[Measurement] = []
    for sample in raw_history:
        if not isinstance(sample, dict):
            raise TypeError("Запись замера должна быть словарём.")
        measurement = Measurement(
            timestamp=datetime.fromisoformat(sample["timestamp"]),
            cpu=ResourceReading(**sample["cpu"]),
            ram=ResourceReading(**sample["ram"]),
        )
        history.append(measurement)

    kind = data["kind"]
    if not isinstance(kind, str):
        raise TypeError("Тип сервера должен быть строкой.")

    thresholds = ThresholdConfig(thresholds_data["cpu"], thresholds_data["ram"])
    return ServerFactory.create(
        kind,
        data["name"],
        data["cpu_cores"],
        data["ram_gb"],
        thresholds,
        tuple(history),
    )


def _reading_to_dict(reading: ResourceReading) -> dict[str, Any]:
    return {
        "load": reading.load,
        "threshold": reading.threshold,
        "exceeded": reading.exceeded,
    }


def _measurement_to_dict(sample: Measurement) -> dict[str, Any]:
    return {
        "timestamp": sample.timestamp.isoformat(),
        "cpu": _reading_to_dict(sample.cpu),
        "ram": _reading_to_dict(sample.ram),
    }


def _alert_to_dict(alert: Alert) -> dict[str, Any]:
    return {
        "server_name": alert.server_name,
        "timestamp": alert.timestamp.isoformat(),
        "resource": alert.resource,
        "reading": _reading_to_dict(alert.reading),
    }


def _server_to_dict(server: BaseServer) -> dict[str, Any]:
    history_data: list[dict[str, Any]] = []
    for sample in server.history:
        history_data.append(_measurement_to_dict(sample))

    return {
        "kind": server.kind,
        "name": server.name,
        "cpu_cores": server.cpu_cores,
        "ram_gb": server.ram_gb,
        "thresholds": {
            "cpu": server.thresholds.cpu,
            "ram": server.thresholds.ram,
        },
        "history": history_data,
    }
