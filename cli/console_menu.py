# Ответственный - DieQQX. Команды меню, ввод и показ результатов.
# Интерактивное меню приложения и обработка пользовательского ввода.

from collections.abc import Callable

from server_monitor.models.exceptions import MonitorError, ValidationError
from server_monitor.models.server import ServerFactory
from server_monitor.services.monitoring_service import MonitoringService
from server_monitor.services.report_service import ReportService


class ConsoleMenu:
    # Связывает команды пользователя с сервисами приложения.

    def __init__(self, monitoring: MonitoringService, reports: ReportService) -> None:
        self._monitoring = monitoring
        self._reports = reports

    def run(self) -> None:
        # Показывать меню до выхода пользователя.
        actions: dict[str, tuple[str, Callable[[], None]]] = {
            "1": ("Добавить сервер", self._add_server),
            "2": ("Удалить сервер", self._remove_server),
            "3": ("Изменить пороги сервера", self._update_thresholds),
            "4": ("Выполнить такт симуляции", self._tick),
            "5": ("Показать журнал предупреждений", self._show_alerts),
            "6": ("Показать отчёт о состоянии", self._show_report),
            "7": ("Экспортировать отчёт в JSON", self._export_report),
            "8": ("Показать характеристики серверов", self._show_servers),
            "9": ("Изменить характеристики сервера", self._update_hardware),
        }
        menu = "\n".join(f"{key}. {label}" for key, (label, _) in actions.items())
        while True:
            print(f"\n{menu}\n0. Выйти")
            try:
                choice = input("Выберите пункт: ").strip()
                if choice == "0":
                    return
                action = actions.get(choice)
                if action is None:
                    print("Выберите пункт от 0 до 9.")
                    continue
                action[1]()
            except MonitorError as error:
                print(f"Ошибка: {error}")
            except (EOFError, KeyboardInterrupt):
                print("\nРабота приложения завершена.")
                return

    def _add_server(self) -> None:
        kind = input(f"Тип ({', '.join(ServerFactory.kinds())}): ")
        name = input("Имя сервера: ")
        cores = _read_integer("Количество ядер CPU")
        ram_gb = _read_integer("Объём RAM в ГБ")
        server = self._monitoring.add_server(kind, name, cores, ram_gb)
        print(f"Сервер «{server.name}» добавлен.")

    def _remove_server(self) -> None:
        name = input("Имя сервера: ").strip()
        self._monitoring.remove_server(name)
        print(f"Сервер «{name}» удалён.")

    def _show_servers(self) -> None:
        servers = self._monitoring.servers
        if not servers:
            print("Зарегистрированных серверов нет.")
            return
        for server in servers:
            print(
                f"{server.name} ({server.kind}) | CPU: {server.cpu_cores} ядер | "
                f"RAM: {server.ram_gb} ГБ | "
                f"Пороги: CPU {server.thresholds.cpu}%, RAM {server.thresholds.ram}%"
            )

    def _update_hardware(self) -> None:
        name = input("Имя сервера: ")
        cores = _read_integer("Новое количество ядер CPU")
        ram_gb = _read_integer("Новый объём RAM в ГБ")
        server = self._monitoring.update_hardware(name, cores, ram_gb)
        print(f"Характеристики сервера «{server.name}» сохранены.")

    def _update_thresholds(self) -> None:
        name = input("Имя сервера: ")
        cpu = _read_integer("Порог CPU (%)")
        ram = _read_integer("Порог RAM (%)")
        self._monitoring.update_thresholds(name, cpu, ram)
        print("Пороги сохранены.")

    def _tick(self) -> None:
        servers = self._monitoring.tick()
        if not servers:
            print("Добавьте сервер для запуска симуляции.")
            return
        for server in servers:
            sample = server.history[-1]
            resources = ", ".join(
                f"{name} {reading.load}%"
                + (" (выше порога)" if reading.exceeded else "")
                for name, reading in sample.resources
            )
            print(f"{server.name}: {resources}")

    def _show_alerts(self) -> None:
        if not self._monitoring.alerts:
            print("Зарегистрированных предупреждений нет.")
            return
        for alert in reversed(self._monitoring.alerts):
            timestamp = alert.timestamp.isoformat(sep=" ", timespec="seconds")
            print(
                f"{timestamp} | {alert.server_name} | {alert.resource} "
                f"{alert.reading.load}% (порог {alert.reading.threshold}%)"
            )

    def _show_report(self) -> None:
        print(self._reports.format_table(self._reports.snapshot()))

    def _export_report(self) -> None:
        print(f"Отчёт сохранён в {self._reports.export()}")


def _read_integer(label: str) -> int:
    try:
        return int(input(f"{label}: "))
    except ValueError as error:
        raise ValidationError(f"{label}: введите целое число.") from error

