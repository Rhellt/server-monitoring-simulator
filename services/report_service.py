# Ответственный - Rhellt
# Сводная статистика по серверам, вывод таблицы в консоль и экспорт отчёта в JSON

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from server_monitor.models.alert import ResourceReading, ThresholdConfig
from server_monitor.models.server import BaseServer
from server_monitor.repositories.json_repository import write_json
from server_monitor.services.monitoring_service import MonitoringService

logger = logging.getLogger(__name__)


# Статистика по одному ресурсу (CPU или RAM) за всю историю замеров
class ResourceStatistics:
    def __init__(
        self,
        latest: ResourceReading,
        minimum: int,
        average: float,
        maximum: int,
        warning_count: int,
    ) -> None:
        self._latest = latest
        self._minimum = minimum
        self._average = average
        self._maximum = maximum
        self._warning_count = warning_count

    @property
    def latest(self) -> ResourceReading:
        return self._latest

    @property
    def minimum(self) -> int:
        return self._minimum

    @property
    def average(self) -> float:
        return self._average

    @property
    def maximum(self) -> int:
        return self._maximum

    @property
    def warning_count(self) -> int:
        return self._warning_count

    # Переводим статистику в словарь для записи в JSON
    def to_dict(self) -> dict[str, Any]:
        return {
            "latest": {
                "load": self._latest.load,
                "threshold": self._latest.threshold,
                "exceeded": self._latest.exceeded,
            },
            "minimum": self._minimum,
            "average": self._average,
            "maximum": self._maximum,
            "warning_count": self._warning_count,
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ResourceStatistics):
            return NotImplemented
        return (
            self._latest == other._latest
            and self._minimum == other._minimum
            and self._average == other._average
            and self._maximum == other._maximum
            and self._warning_count == other._warning_count
        )

    def __repr__(self) -> str:
        return (
            f"ResourceStatistics(latest={self._latest!r}, minimum={self._minimum}, "
            f"average={self._average}, maximum={self._maximum}, "
            f"warning_count={self._warning_count})"
        )


# Характеристики и текущее состояние одного сервера
class ServerStatus:
    def __init__(
        self,
        name: str,
        kind: str,
        cpu_cores: int,
        ram_gb: int,
        thresholds: ThresholdConfig,
        measurements: int,
        measured_at: str | None,
        status: str,
        cpu: ResourceStatistics | None,
        ram: ResourceStatistics | None,
    ) -> None:
        self._name = name
        self._kind = kind
        self._cpu_cores = cpu_cores
        self._ram_gb = ram_gb
        self._thresholds = thresholds
        self._measurements = measurements
        self._measured_at = measured_at
        self._status = status
        self._cpu = cpu
        self._ram = ram

    @property
    def name(self) -> str:
        return self._name

    @property
    def kind(self) -> str:
        return self._kind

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
    def measurements(self) -> int:
        return self._measurements

    @property
    def measured_at(self) -> str | None:
        return self._measured_at

    @property
    def status(self) -> str:
        return self._status

    @property
    def cpu(self) -> ResourceStatistics | None:
        return self._cpu

    @property
    def ram(self) -> ResourceStatistics | None:
        return self._ram

    # Переводим состояние сервера в словарь для JSON
    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self._name,
            "kind": self._kind,
            "cpu_cores": self._cpu_cores,
            "ram_gb": self._ram_gb,
            "thresholds": {
                "cpu": self._thresholds.cpu,
                "ram": self._thresholds.ram,
            },
            "measurements": self._measurements,
            "measured_at": self._measured_at,
            "status": self._status,
            "cpu": self._cpu.to_dict() if self._cpu is not None else None,
            "ram": self._ram.to_dict() if self._ram is not None else None,
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ServerStatus):
            return NotImplemented
        return (
            self._name == other._name
            and self._kind == other._kind
            and self._cpu_cores == other._cpu_cores
            and self._ram_gb == other._ram_gb
            and self._thresholds == other._thresholds
            and self._measurements == other._measurements
            and self._measured_at == other._measured_at
            and self._status == other._status
            and self._cpu == other._cpu
            and self._ram == other._ram
        )

    def __repr__(self) -> str:
        return f"ServerStatus(name={self._name!r}, status={self._status!r})"


# Общий снимок отчёта: время создания, все серверы и число предупреждений
class StatusReport:
    def __init__(
        self,
        generated_at: str,
        servers: tuple[ServerStatus, ...],
        alert_count: int,
    ) -> None:
        self._generated_at = generated_at
        self._servers = servers
        self._alert_count = alert_count

    @property
    def generated_at(self) -> str:
        return self._generated_at

    @property
    def servers(self) -> tuple[ServerStatus, ...]:
        return self._servers

    @property
    def alert_count(self) -> int:
        return self._alert_count

    def to_dict(self) -> dict[str, Any]:
        servers_data: list[dict[str, Any]] = []
        for server in self._servers:
            servers_data.append(server.to_dict())

        return {
            "generated_at": self._generated_at,
            "servers": servers_data,
            "alert_count": self._alert_count,
        }

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, StatusReport):
            return NotImplemented
        return (
            self._generated_at == other._generated_at
            and self._servers == other._servers
            and self._alert_count == other._alert_count
        )

    def __repr__(self) -> str:
        return (
            f"StatusReport(generated_at={self._generated_at!r}, "
            f"servers={len(self._servers)}, alert_count={self._alert_count})"
        )


# Сервис отчётности: собирает данные, формирует таблицу и сохраняет отчёт в JSON
class ReportService:
    def __init__(self, monitoring: MonitoringService, export_path: Path) -> None:
        self._monitoring = monitoring
        self._export_path = export_path

    # Собрать свежий снимок по всем серверам
    def snapshot(self) -> StatusReport:
        now_str = datetime.now().astimezone().isoformat()
        server_statuses: list[ServerStatus] = []

        for server in self._monitoring.servers:
            server_statuses.append(_build_server_status(server))

        return StatusReport(
            generated_at=now_str,
            servers=tuple(server_statuses),
            alert_count=len(self._monitoring.alerts),
        )

    # Сделать красивую таблицу и краткую статистику для вывода в консоль
    def format_table(self, report: StatusReport) -> str:
        lines: list[str] = [
            f"Отчёт от {report.generated_at}",
            f"Предупреждений в журнале: {report.alert_count}",
        ]

        if not report.servers:
            lines.append("Зарегистрированных серверов нет.")
            return "\n".join(lines)

        # Собираем строки таблицы: сначала шапка, потом данные по каждому серверу
        rows: list[list[str]] = [
            ["Сервер", "Тип", "Ядер", "RAM, ГБ", "CPU", "RAM", "Состояние"]
        ]
        for server in report.servers:
            rows.append(
                [
                    server.name,
                    server.kind,
                    str(server.cpu_cores),
                    str(server.ram_gb),
                    _format_resource(server.cpu),
                    _format_resource(server.ram),
                    server.status,
                ]
            )

        # Считаем ширину каждого столбца, чтобы всё выровнялось ровно
        col_count = len(rows[0])
        widths: list[int] = [0] * col_count
        for row in rows:
            for index in range(col_count):
                cell_len = len(row[index])
                if cell_len > widths[index]:
                    widths[index] = cell_len

        # Выравниваем ячейки и склеиваем строки через " | "
        for row in rows:
            padded_cells: list[str] = []
            for index in range(col_count):
                padded_cells.append(row[index].ljust(widths[index]))
            lines.append(" | ".join(padded_cells).rstrip())

        lines.append('Ресурсы показаны в формате "загрузка / порог на момент замера".')

        # Добавляем подробную статистику (мин / сред / макс) по каждому серверу
        for server in report.servers:
            lines.append(
                f"{server.name}: пороги для новых замеров CPU {server.thresholds.cpu}%, "
                f"RAM {server.thresholds.ram}%, замеров {server.measurements}"
            )
            if server.cpu is not None and server.ram is not None:
                lines.append(f"  Последний замер: {server.measured_at}")
                for label, stats in (("CPU", server.cpu), ("RAM", server.ram)):
                    lines.append(
                        f"  {label}: мин. {stats.minimum}%, "
                        f"сред. {stats.average:.1f}%, "
                        f"макс. {stats.maximum}%, "
                        f"предупреждений {stats.warning_count}"
                    )

        return "\n".join(lines)

    # Сохранить отчёт на диск в JSON и вернуть путь к файлу
    def export(self) -> Path:
        report = self.snapshot()
        write_json(self._export_path, report.to_dict())
        logger.info("Отчёт экспортирован в %s", self._export_path)
        return self._export_path


# Вспомогательные функции для подсчёта статистики и форматирования


def _build_server_status(server: BaseServer) -> ServerStatus:
    latest = server.latest
    cpu_stats: ResourceStatistics | None = None
    ram_stats: ResourceStatistics | None = None
    status = "Нет замеров"

    if latest is not None:
        cpu_readings: list[ResourceReading] = []
        ram_readings: list[ResourceReading] = []
        for sample in server.history:
            cpu_readings.append(sample.cpu)
            ram_readings.append(sample.ram)

        cpu_stats = _calculate_statistics(cpu_readings)
        ram_stats = _calculate_statistics(ram_readings)

        if latest.cpu.exceeded or latest.ram.exceeded:
            status = "Перегрузка"
        else:
            status = "В норме"

    return ServerStatus(
        name=server.name,
        kind=server.kind,
        cpu_cores=server.cpu_cores,
        ram_gb=server.ram_gb,
        thresholds=server.thresholds,
        measurements=len(server.history),
        measured_at=latest.timestamp.isoformat() if latest is not None else None,
        status=status,
        cpu=cpu_stats,
        ram=ram_stats,
    )


# Считаем минимум, среднее, максимум и количество превышений
def _calculate_statistics(readings: list[ResourceReading]) -> ResourceStatistics:
    loads: list[int] = []
    warning_count = 0

    for reading in readings:
        loads.append(reading.load)
        if reading.exceeded:
            warning_count += 1

    average_load = round(sum(loads) / len(loads), 2)

    return ResourceStatistics(
        latest=readings[-1],
        minimum=min(loads),
        average=average_load,
        maximum=max(loads),
        warning_count=warning_count,
    )


def _format_resource(stats: ResourceStatistics | None) -> str:
    if stats is None:
        return "-"
    return f"{stats.latest.load}% / {stats.latest.threshold}%"
