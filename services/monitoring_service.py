# Ответственный - DieQQX. Управление серверами, такты симуляции и проверка порогов.
# Управление серверами, такты симуляции и журнал предупреждений.

import logging
from dataclasses import replace
from datetime import datetime
from random import Random

from server_monitor.models.alert import Alert, ResourceReading, ThresholdConfig
from server_monitor.models.exceptions import DuplicateServerError, ServerNotFoundError
from server_monitor.models.server import BaseServer, Measurement, ServerFactory
from server_monitor.repositories.json_repository import (
    MonitoringRepository,
    MonitoringState,
)

logger = logging.getLogger(__name__)


class MonitoringService:
    # Выполняет операции мониторинга и сохраняет их результаты.

    def __init__(
        self, repository: MonitoringRepository, random_source: Random | None = None
    ) -> None:
        self._repository = repository
        self._state = repository.load()
        self._random_source = random_source if random_source is not None else Random()

    @property
    def servers(self) -> tuple[BaseServer, ...]:
        # Вернуть зарегистрированные серверы.
        return self._state.servers

    @property
    def alerts(self) -> tuple[Alert, ...]:
        # Вернуть журнал предупреждений в порядке регистрации.
        return self._state.alerts

    def add_server(
        self, kind: str, name: str, cpu_cores: int, ram_gb: int
    ) -> BaseServer:
        # Создать сервер и сохранить его характеристики.
        server = ServerFactory.create(kind, name, cpu_cores, ram_gb)
        if any(item.name.casefold() == server.name.casefold() for item in self.servers):
            raise DuplicateServerError(f"Сервер «{server.name}» уже существует.")
        self._save(replace(self._state, servers=(*self.servers, server)))
        logger.info("Добавлен сервер %s (%s)", server.name, server.kind)
        return server

    def remove_server(self, name: str) -> None:
        # Удалить сервер из мониторинга, сохранив записи журнала.
        server = self._find_server(name)
        servers = tuple(item for item in self.servers if item is not server)
        self._save(replace(self._state, servers=servers))
        logger.info("Удалён сервер %s", server.name)

    def update_thresholds(self, name: str, cpu: int, ram: int) -> None:
        # Проверить и сохранить новые пороги выбранного сервера.
        server = self._find_server(name)
        self._replace_server(
            server, replace(server, thresholds=ThresholdConfig(cpu, ram))
        )
        logger.info("Изменены пороги %s: CPU=%s%% RAM=%s%%", server.name, cpu, ram)

    def update_hardware(self, name: str, cpu_cores: int, ram_gb: int) -> BaseServer:
        # Изменить характеристики сервера, сохранив пороги и историю замеров.
        server = self._find_server(name)
        updated = replace(server, cpu_cores=cpu_cores, ram_gb=ram_gb)
        self._replace_server(server, updated)
        logger.info(
            "Изменены характеристики %s: CPU=%d ядер, RAM=%d ГБ",
            updated.name,
            updated.cpu_cores,
            updated.ram_gb,
        )
        return updated

    def tick(self) -> tuple[BaseServer, ...]:
        # Выполнить один такт симуляции и сохранить замеры всех серверов.
        if not self.servers:
            return ()
        timestamp = datetime.now().astimezone()
        updated_servers = []
        new_alerts = []
        for server in self.servers:
            cpu, ram = server.simulate_load(self._random_source)
            sample = Measurement(
                timestamp,
                ResourceReading(cpu, server.thresholds.cpu),
                ResourceReading(ram, server.thresholds.ram),
            )
            updated_servers.append(replace(server, history=(*server.history, sample)))
            new_alerts.extend(sample.alerts_for(server.name))

        servers = tuple(updated_servers)
        self._save(MonitoringState(servers, (*self.alerts, *new_alerts)))
        logger.info(
            "Такт симуляции: серверов %d, предупреждений %d",
            len(servers),
            len(new_alerts),
        )
        for alert in new_alerts:
            logger.warning(
                "%s: %s %d%% выше порога %d%%",
                alert.server_name,
                alert.resource,
                alert.reading.load,
                alert.reading.threshold,
            )
        return servers

    def _find_server(self, name: str) -> BaseServer:
        key = name.strip().casefold()
        for server in self.servers:
            if server.name.casefold() == key:
                return server
        raise ServerNotFoundError(f"Сервер «{name}» не найден.")

    def _replace_server(self, original: BaseServer, updated: BaseServer) -> None:
        servers = tuple(updated if item is original else item for item in self.servers)
        self._save(replace(self._state, servers=servers))

    def _save(self, state: MonitoringState) -> None:
        self._repository.save(state)
        self._state = state
