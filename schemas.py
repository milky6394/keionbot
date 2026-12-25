from pydantic import BaseModel
from typing import List, Optional


class LoginRequest(BaseModel):
    password: str


class MemberCheckRequest(BaseModel):
    username: str


class MemberProfileRequest(BaseModel):
    username: str
    furigana: str
    grade: int
    member_class: str
    course: str
    number: str
    gender: str
    dormitory: bool
    room: Optional[int] = None
    single: bool
    line: str
    multi: str


class RegisterRequest(MemberProfileRequest):
    pass


class UpdateMemberRequest(MemberProfileRequest):
    pass


class DeleteAccountRequest(BaseModel):
    username: str


class BandMemberItem(BaseModel):
    username: str
    instrument: Optional[str] = None
    part: Optional[str] = None


class BandRegisterRequest(BaseModel):
    band_name: str
    current_songs: Optional[str] = None
    members: List[BandMemberItem]


class BandUpdateRequest(BaseModel):
    band_id: int
    band_name: str
    current_songs: Optional[str] = None
    members: List[BandMemberItem]


class BandDeleteRequest(BaseModel):
    band_id: int


class AdminUserUpdateRequest(BaseModel):
    username: str
    furigana: Optional[str] = None
    grade: Optional[int] = None
    member_class: Optional[str] = None
    course: Optional[str] = None
    number: Optional[str] = None
    gender: Optional[str] = None
    dormitory: Optional[bool] = None
    room: Optional[int] = None
    single: Optional[bool] = None
    line: Optional[str] = None
    multi: Optional[str] = None
    instrument: Optional[str] = None
