from google.protobuf.internal import containers as _containers
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from typing import ClassVar as _ClassVar, Iterable as _Iterable, Mapping as _Mapping, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Resource(_message.Message):
    __slots__ = ("resource_id",)
    RESOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    resource_id: str
    def __init__(self, resource_id: _Optional[str] = ...) -> None: ...

class Balance(_message.Message):
    __slots__ = ("resource_id", "remaining")
    RESOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    REMAINING_FIELD_NUMBER: _ClassVar[int]
    resource_id: str
    remaining: int
    def __init__(self, resource_id: _Optional[str] = ..., remaining: _Optional[int] = ...) -> None: ...

class ChangeRequest(_message.Message):
    __slots__ = ("transaction_id", "resource_id", "units", "expected_revision")
    TRANSACTION_ID_FIELD_NUMBER: _ClassVar[int]
    RESOURCE_ID_FIELD_NUMBER: _ClassVar[int]
    UNITS_FIELD_NUMBER: _ClassVar[int]
    EXPECTED_REVISION_FIELD_NUMBER: _ClassVar[int]
    transaction_id: str
    resource_id: str
    units: int
    expected_revision: int
    def __init__(self, transaction_id: _Optional[str] = ..., resource_id: _Optional[str] = ..., units: _Optional[int] = ..., expected_revision: _Optional[int] = ...) -> None: ...

class Receipt(_message.Message):
    __slots__ = ("revision", "affected")
    REVISION_FIELD_NUMBER: _ClassVar[int]
    AFFECTED_FIELD_NUMBER: _ClassVar[int]
    revision: int
    affected: _containers.RepeatedCompositeFieldContainer[Balance]
    def __init__(self, revision: _Optional[int] = ..., affected: _Optional[_Iterable[_Union[Balance, _Mapping]]] = ...) -> None: ...
