from pydantic import BaseModel, Field
from typing import Optional, Literal


class LoginRequest(BaseModel):
    password: str

class TokenResponse(BaseModel):
    token: str


class TaskCreate(BaseModel):
    category:         Literal["house", "move", "read", "create"] = "house"
    emoji:            str = "⭐"
    name:             str = Field(..., min_length=1)
    description:      str = ""
    crystals:         int = Field(3, ge=1, le=100)
    active:           int = Field(1, ge=0, le=1)
    requires_confirm: int = Field(1, ge=0, le=1)

class TaskUpdate(TaskCreate):
    pass

class TaskOut(BaseModel):
    id:               int
    category:         str
    emoji:            str
    name:             str
    description:      str
    crystals:         int
    active:           int
    requires_confirm: int
    created_at:       str
    done_today:       Optional[str] = None


class RewardCreate(BaseModel):
    category:    Literal["screen", "special"] = "screen"
    emoji:       str = "🎁"
    name:        str = Field(..., min_length=1)
    description: str = ""
    cost:        int = Field(10, ge=1, le=9999)
    active:      int = Field(1, ge=0, le=1)

class RewardUpdate(RewardCreate):
    pass

class RewardOut(BaseModel):
    id:          int
    category:    str
    emoji:       str
    name:        str
    description: str
    cost:        int
    active:      int


class ApproveRequest(BaseModel):
    note: str = ""

class RejectRequest(BaseModel):
    note: str = "Попробуй ещё раз!"

class CompletionOut(BaseModel):
    id:               int
    task_id:          int
    name:             str
    emoji:            str
    category:         str
    description:      str
    crystals_awarded: int
    completed_at:     str
    note:             str


class BalanceOut(BaseModel):
    crystals:     int
    total_earned: int

class AdjustRequest(BaseModel):
    amount: int
    note:   str = ""


class HistoryItem(BaseModel):
    type:   str
    status: str
    amount: int
    name:   str
    emoji:  str
    time:   str
    note:   str = ""


class StatsOut(BaseModel):
    balance:            BalanceOut
    pending_count:      int
    today_approved:     int
    total_active_tasks: int
