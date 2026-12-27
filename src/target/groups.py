from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from itertools import islice

from lib.crypto import DIRECTION_SOURCE_TO_TARGET, CryptoError, build_nonce, decrypt_payload
from lib.protocol import (
    MAX_WINDOW_DATA_PACKETS,
    REPAIR_DELAY_SECONDS,
    REPAIR_REPEAT_SECONDS,
    PacketHeader,
    PacketType,
    pack_header,
    xor_bytes,
)


@dataclass(slots=True)
class _Group:
    next_repair: float
    repair_sent: bool = False
    total_messages: int = 0  # 0 until an authenticated data packet arrives
    plain: dict[int, bytes] = field(default_factory=dict)
    sealed: list[bytes] = field(default_factory=list)
    check: tuple[PacketHeader, bytes] | None = None

    def missing(self) -> Iterator[int]:
        # Without data, the claim of the check packet is only good enough to ask for a resend.
        total = self.total_messages or (self.check[0].total_messages if self.check else 0)
        return (index for index in range(1, total) if index not in self.plain)


class GroupAssembler:
    """Collects packets into groups, and releases the complete groups in order.

    Check packets are not authenticated. They never set `total_groups` or a group size.
    """

    def __init__(self, key: bytes) -> None:
        self._key = key
        self._groups: dict[int, _Group] = {}
        self._ready: dict[int, bytes] = {}
        self._lowest_incomplete = 1
        self.total_groups = 0  # 0 until an authenticated data packet arrives
        self.first_group_size = 0

    def accepts(self, header: PacketHeader) -> bool:
        if self.total_groups and header.total_groups != self.total_groups:
            return False
        if not 1 <= header.group_index <= header.total_groups:
            return False
        if header.group_index >= self._lowest_incomplete + MAX_WINDOW_DATA_PACKETS:
            return False
        if header.packet_type == PacketType.CHECK:
            return header.message_index == header.total_messages >= 2
        return 1 <= header.message_index < header.total_messages

    def is_complete(self, group_index: int) -> bool:
        return group_index < self._lowest_incomplete or group_index in self._ready

    def add(self, header: PacketHeader, payload: bytes, now: float) -> bool:
        """Store a packet of an incomplete group. Return True if it gave new data."""
        if header.packet_type == PacketType.CHECK:
            self._group(header.group_index, now).check = (header, payload)
            return self._rebuild(header.group_index, now)
        if not self._add_data(header, payload, now):
            return False
        self._rebuild(header.group_index, now)
        return True

    def take_ready(self) -> Iterator[bytes]:
        while self._lowest_incomplete in self._ready:
            data = self._ready.pop(self._lowest_incomplete)
            self._lowest_incomplete += 1
            yield data

    def all_taken(self) -> bool:
        return 0 < self.total_groups < self._lowest_incomplete

    def due_repairs(self, now: float, max_indexes: int) -> Iterator[tuple[int, list[int]]]:
        for group_index, group in self._groups.items():
            if now < group.next_repair:
                continue
            group.next_repair = now + REPAIR_REPEAT_SECONDS
            missing = list(islice(group.missing(), max_indexes))
            if missing:
                group.repair_sent = True
                yield group_index, missing

    def _group(self, group_index: int, now: float) -> _Group:
        group = self._groups.get(group_index)
        if group is None:
            group = self._groups[group_index] = _Group(now + REPAIR_DELAY_SECONDS)
        return group

    def _add_data(self, header: PacketHeader, payload: bytes, now: float) -> bool:
        known = self._groups.get(header.group_index)
        if known is not None and (
            header.message_index in known.plain
            or known.total_messages not in (0, header.total_messages)
        ):
            return False
        nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, header.group_index, header.message_index)
        try:
            plain = decrypt_payload(self._key, nonce, payload, pack_header(header))
        except CryptoError:
            return False

        group = self._group(header.group_index, now)
        self.total_groups = header.total_groups
        group.total_messages = header.total_messages
        group.plain[header.message_index] = plain
        group.sealed.append(payload)
        if not group.repair_sent:
            group.next_repair = now + REPAIR_DELAY_SECONDS
        if len(group.plain) == group.total_messages - 1:
            self._complete(header.group_index, group)
        return True

    def _rebuild(self, group_index: int, now: float) -> bool:
        group = self._groups.get(group_index)
        if group is None or group.check is None:
            return False
        header, payload = group.check
        if group.total_messages not in (0, header.total_messages):
            group.check = None
            return False
        if len(group.plain) != header.total_messages - 2:
            return False
        group.check = None
        missing = next(i for i in range(1, header.total_messages) if i not in group.plain)
        rebuilt = replace(header, packet_type=PacketType.DATA, message_index=missing)
        return self._add_data(rebuilt, xor_bytes([*group.sealed, payload]), now)

    def _complete(self, group_index: int, group: _Group) -> None:
        if group_index == 1:
            self.first_group_size = len(group.plain)
        self._ready[group_index] = b"".join(
            group.plain[index] for index in range(1, group.total_messages)
        )
        del self._groups[group_index]
