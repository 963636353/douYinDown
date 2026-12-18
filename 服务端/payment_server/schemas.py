"""Pydantic request schemas for the payment & statistics FastAPI server."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, UUID5

DeviceId = Annotated[str, Field(min_length=8, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")]


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deviceId: DeviceId
    deviceToken: Annotated[str, Field(min_length=43, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")] | None = None
    legacyDeviceId: DeviceId | None = None


class NewOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deviceId: DeviceId
    planId: Annotated[str, Field(min_length=1, max_length=64)]


class Startup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    uuid: UUID5


class DownloadCount(Startup):
    # 兼容已安装的上一版统计客户端：旧 report_id 忽略，不再去重。
    model_config = ConfigDict(extra="ignore")
    count: Annotated[StrictInt, Field(gt=0, le=1000000)]
