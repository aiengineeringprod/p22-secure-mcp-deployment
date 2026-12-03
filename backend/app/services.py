"""Assembled dependencies handed to every tool. Built once in the lifespan, shared by all requests."""

from dataclasses import dataclass

from .config import Settings
from .db import Store
from .downstream.ticket_system import TicketSystem


@dataclass
class Services:
    settings: Settings
    store: Store
    tickets: TicketSystem
