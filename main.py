# Распределение работы:
# DieQQX - модели серверов и предупреждений, симуляция нагрузки и консольное меню
# Rhellt - хранение в JSON, отчёты, экспорт, логирование и запуск приложения
# Ответственный за этот файл - Rhellt

import logging
import sys
from pathlib import Path


# Главная функция: создаёт папку data, настраивает логи и запускает меню
def main() -> int:
    # Находим папку server_monitor; если файл запущен напрямую, добавляем корень в sys.path
    project_dir = Path(__file__).resolve().parent
    if not __package__:
        sys.path.insert(0, str(project_dir.parent))

    # Подключаем нужные классы проекта
    from server_monitor.cli.console_menu import ConsoleMenu
    from server_monitor.models.exceptions import StorageError
    from server_monitor.repositories.json_repository import JsonMonitoringRepository
    from server_monitor.services.monitoring_service import MonitoringService
    from server_monitor.services.report_service import ReportService

    # Пути к рабочим файлам в папке data
    data_dir = project_dir / "data"
    log_file = data_dir / "monitor.log"
    state_file = data_dir / "monitoring_state.json"
    legacy_file = project_dir.parent / "server_monitor_data.json"
    report_file = data_dir / "latest_report.json"

    # Подготавливаем папку, логирование и загрузку сохранённых данных
    try:
        data_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=log_file,
            encoding="utf-8",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
        )
        repository = JsonMonitoringRepository(state_file, legacy_file)
        monitoring = MonitoringService(repository)
    except (OSError, StorageError) as error:
        print(f"Ошибка запуска: {error}")
        return 1

    # Пишем в лог старт программы и открываем консольное меню
    logger = logging.getLogger("server_monitor")
    logger.info("Мониторинг запущен. Серверов: %d", len(monitoring.servers))

    reports = ReportService(monitoring, report_file)
    menu = ConsoleMenu(monitoring, reports)
    menu.run()

    logger.info("Мониторинг завершён")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
