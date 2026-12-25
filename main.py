from datetime import date
import hashlib
import os
from typing import Dict, List, Optional, Set

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import supabase
from schemas import (
    AdminUserUpdateRequest,
    BandDeleteRequest,
    BandMemberItem,
    BandRegisterRequest,
    BandUpdateRequest,
    DeleteAccountRequest,
    LoginRequest,
    MemberCheckRequest,
    MemberProfileRequest,
    RegisterRequest,
    UpdateMemberRequest,
)

# --------------------------------------------------
# FastAPI アプリ初期化 & CORS設定
# --------------------------------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_ERROR_RESPONSE = {"success": False, "message": "データベース接続エラー"}


# --------------------------------------------------
# ヘルパー関数
# --------------------------------------------------
def build_member_payload(req: MemberProfileRequest, include_username: bool = False) -> Dict:
    payload = {
        "furigana": req.furigana.strip(),
        "grade": req.grade,
        "class": req.member_class.strip(),
        "course": req.course.strip(),
        "number": req.number.strip(),
        "gender": req.gender.strip(),
        "dormitory": req.dormitory,
        "room": req.room,
        "single": req.single,
        "line": req.line.strip(),
        "multi": req.multi.strip(),
        "update": date.today().isoformat(),
    }
    if include_username:
        payload["username"] = req.username.strip()
    return payload


def extract_member_part(member: BandMemberItem) -> str:
    return (member.instrument or member.part or "").strip()


def build_band_member_records(band_id: int, members: List[BandMemberItem]) -> List[Dict]:
    records = []
    for member in members:
        username = member.username.strip()
        if not username:
            continue
        records.append({
            "band_id": band_id,
            "username": username,
            "part": extract_member_part(member),
        })
    return records


def sync_member_band_details(usernames: Set[str]) -> None:
    clean_usernames = {u.strip() for u in usernames if u and u.strip()}
    if not clean_usernames or not supabase:
        return

    bands_res = supabase.table("bands").select("id, band_name").execute()
    band_name_map = {band["id"]: band["band_name"] for band in (bands_res.data or [])}

    members_res = supabase.table("band_members").select("*").execute()
    user_bands_map: Dict[str, List[str]] = {u: [] for u in clean_usernames}
    user_instruments_map: Dict[str, List[str]] = {u: [] for u in clean_usernames}

    for row in (members_res.data or []):
        username = row.get("username")
        if username not in clean_usernames:
            continue

        band_name = band_name_map.get(row.get("band_id"), "")
        if band_name and band_name not in user_bands_map[username]:
            user_bands_map[username].append(band_name)

        instrument = str(row.get("part") or row.get("instrument") or "").strip()
        for part in instrument.split():
            if part not in user_instruments_map[username]:
                user_instruments_map[username].append(part)

    for username in clean_usernames:
        supabase.table("members").update({
            "band": ", ".join(user_bands_map[username]),
            "instrument": " ".join(user_instruments_map[username]),
        }).eq("username", username).execute()


# --------------------------------------------------
# 認証・部員 API
# --------------------------------------------------
@app.post("/api/verify-password")
def verify_password(req: LoginRequest):
    stored_hash = os.getenv("ADMIN_PASSWORD_HASH", "").strip()
    salt = os.getenv("ADMIN_SALT", "").strip()
    clean_password = req.password.strip()

    hashed_input = hashlib.sha256((clean_password + salt).encode("utf-8")).hexdigest()

    if hashed_input == stored_hash:
        return {"success": True, "message": "パスワード認証成功"}
    return {"success": False, "message": "パスワードが正しくありません"}


@app.post("/api/check-member")
def check_member(req: MemberCheckRequest):
    username = req.username.strip()
    if not username:
        return {"success": False, "message": "名前を入力してください"}
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        response = supabase.table("members").select("*").eq("username", username).execute()
        if response.data:
            return {
                "success": True,
                "is_new_user": False,
                "user_data": response.data[0],
                "message": f"おかえりなさい、{username}さん！",
            }
        return {
            "success": True,
            "is_new_user": True,
            "message": f"{username}さんは未登録です。プロフィールを入力してください。",
        }
    except Exception as e:
        print(f"Database error in check_member: {e}")
        return {"success": False, "message": "データベース処理エラー"}


@app.post("/api/register-member")
def register_member(req: RegisterRequest):
    if not req.username.strip():
        return {"success": False, "message": "名前を入力してください"}
    if not req.furigana.strip():
        return {"success": False, "message": "フリガナを入力してください"}
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        new_data = build_member_payload(req, include_username=True)
        res = supabase.table("members").insert(new_data).execute()
        created_user = res.data[0] if res.data else new_data

        return {
            "success": True,
            "user_data": created_user,
            "message": f"ようこそ！{req.username.strip()}さんの部員登録が完了しました。",
        }
    except Exception as e:
        print(f"Database error in register_member: {e}")
        return {"success": False, "message": "登録処理中にエラーが発生しました"}


@app.put("/api/update-member")
def update_member(req: UpdateMemberRequest):
    username = req.username.strip()
    if not username:
        return {"success": False, "message": "ユーザー名が不整合です"}
    if not req.furigana.strip():
        return {"success": False, "message": "フリガナを入力してください"}
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        updated_data = build_member_payload(req, include_username=False)
        res = supabase.table("members").update(updated_data).eq("username", username).execute()

        if res.data:
            return {
                "success": True,
                "user_data": res.data[0],
                "message": "プロフィール情報を更新しました。",
            }
        return {"success": False, "message": "対象の部員が見つかりませんでした"}
    except Exception as e:
        print(f"Database error in update_member: {e}")
        return {"success": False, "message": "更新処理中にエラーが発生しました"}


@app.get("/api/get-members")
def get_members():
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        res = supabase.table("members").select("*").order("grade").order("number").execute()
        return {"success": True, "members": res.data or []}
    except Exception as e:
        print(f"Database error in get_members: {e}")
        return {"success": False, "message": "部員データの取得に失敗しました"}


@app.post("/api/delete-account")
def delete_account(req: DeleteAccountRequest):
    username = req.username.strip()
    if not username:
        return {"success": False, "message": "ユーザー名が指定されていません"}
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        check_res = supabase.table("members").select("username").eq("username", username).execute()
        if not check_res.data:
            return {"success": False, "message": "対象の部員が見つかりませんでした"}

        supabase.table("band_members").delete().eq("username", username).execute()
        res = supabase.table("members").delete().eq("username", username).execute()

        if res.data:
            return {
                "success": True,
                "message": f"{username}さんのアカウントを削除（退部完了）しました。",
            }
        return {"success": False, "message": "削除処理に失敗しました"}
    except Exception as e:
        print(f"Database error in delete_account: {e}")
        return {"success": False, "message": "削除処理中にエラーが発生しました"}


# --------------------------------------------------
# バンド API
# --------------------------------------------------
@app.post("/api/register-band")
def register_band(req: BandRegisterRequest):
    band_name = req.band_name.strip()
    if not band_name:
        return {"success": False, "message": "バンド名を入力してください"}
    if not req.members:
        return {"success": False, "message": "メンバーを1人以上追加してください"}
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        existing = supabase.table("bands").select("id").eq("band_name", band_name).execute()
        if existing.data:
            return {"success": False, "message": "そのバンド名は既に登録されています"}

        band_res = supabase.table("bands").insert({
            "band_name": band_name,
            "current_songs": (req.current_songs or "").strip(),
        }).execute()
        if not band_res.data:
            return {"success": False, "message": "バンドの作成に失敗しました"}

        created_band_id = band_res.data[0]["id"]
        member_records = build_band_member_records(created_band_id, req.members)

        if member_records:
            supabase.table("band_members").insert(member_records).execute()
            sync_member_band_details({record["username"] for record in member_records})

        return {"success": True, "message": f"バンド「{band_name}」を登録しました！"}
    except Exception as e:
        print(f"Database error in register_band: {e}")
        return {"success": False, "message": "バンド登録処理中にエラーが発生しました"}


@app.get("/api/get-bands")
def get_bands():
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        bands_res = supabase.table("bands").select("*").order("id", desc=True).execute()
        bands = bands_res.data or []
        if not bands:
            return {"success": True, "bands": []}

        members_res = supabase.table("band_members").select("*").execute()
        members_by_band: Dict[int, List[Dict]] = {}
        for row in (members_res.data or []):
            members_by_band.setdefault(row["band_id"], []).append(row)

        result = [
            {
                "id": band["id"],
                "band_name": band["band_name"],
                "current_songs": band.get("current_songs") or "",
                "created_at": band.get("created_at"),
                "members": members_by_band.get(band["id"], []),
            }
            for band in bands
        ]
        return {"success": True, "bands": result}
    except Exception as e:
        print(f"Database error in get_bands: {e}")
        return {"success": False, "message": "バンド一覧の取得に失敗しました"}


@app.get("/api/get-band/{band_id}")
def get_band_detail(band_id: int):
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        band_res = supabase.table("bands").select("*").eq("id", band_id).execute()
        if not band_res.data:
            return {"success": False, "message": "指定されたバンドが見つかりません"}

        band = band_res.data[0]
        members_res = supabase.table("band_members").select("*").eq("band_id", band_id).execute()

        formatted_members = []
        for row in (members_res.data or []):
            inst = row.get("instrument") or row.get("part") or ""
            formatted_members.append({
                "username": row.get("username", ""),
                "instrument": inst,
                "part": inst,
            })

        return {
            "success": True,
            "band": {
                "id": band["id"],
                "band_name": band["band_name"],
                "current_songs": band.get("current_songs") or "",
                "members": formatted_members,
            },
        }
    except Exception as e:
        print(f"Database error in get_band_detail: {e}")
        return {"success": False, "message": "バンド情報の取得に失敗しました"}


@app.post("/api/update-band")
def update_band(data: BandUpdateRequest):
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        # 更新前に旧メンバーを取得（バンドから外れたメンバーの部員名簿も同期するため）
        old_members_res = supabase.table("band_members").select("username").eq("band_id", data.band_id).execute()
        affected_usernames = {row["username"] for row in (old_members_res.data or []) if row.get("username")}

        band_updates = {"band_name": data.band_name.strip()}
        if data.current_songs is not None:
            band_updates["current_songs"] = data.current_songs.strip()
        supabase.table("bands").update(band_updates).eq("id", data.band_id).execute()

        supabase.table("band_members").delete().eq("band_id", data.band_id).execute()

        new_members = build_band_member_records(data.band_id, data.members)
        if new_members:
            supabase.table("band_members").insert(new_members).execute()
            affected_usernames.update(record["username"] for record in new_members)

        sync_member_band_details(affected_usernames)
        return {"success": True, "message": "バンド情報と部員名簿を更新しました！"}
    except Exception as e:
        print(f"Database error in update_band: {e}")
        return {"success": False, "message": f"バンド情報の更新に失敗しました: {str(e)}"}


@app.post("/api/delete-band")
def delete_band(data: BandDeleteRequest):
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        # 削除前に所属メンバーを取得（削除後に部員名簿の所属バンド・楽器を再同期するため）
        old_members_res = supabase.table("band_members").select("username").eq("band_id", data.band_id).execute()
        affected_usernames = {row["username"] for row in (old_members_res.data or []) if row.get("username")}

        supabase.table("band_members").delete().eq("band_id", data.band_id).execute()
        res = supabase.table("bands").delete().eq("id", data.band_id).execute()

        if not res.data:
            return {"success": False, "message": "対象のバンドが見つからないか、削除に失敗しました"}

        sync_member_band_details(affected_usernames)
        return {"success": True, "message": "バンドを削除しました！"}
    except Exception as e:
        print(f"Database error in delete_band: {e}")
        return {"success": False, "message": "バンドの削除に失敗しました"}


# --------------------------------------------------
# 管理者 API
# --------------------------------------------------
@app.get("/api/admin/users")
def get_admin_users():
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        res = supabase.table("members").select("*").order("grade").order("number").execute()
        return {"success": True, "users": res.data or []}
    except Exception as e:
        print(f"Error fetching users for admin: {e}")
        return {"success": False, "message": "ユーザー一覧の取得に失敗しました"}


@app.delete("/api/admin/users/{username}")
def delete_user_by_admin(username: str):
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        supabase.table("band_members").delete().eq("username", username).execute()
        supabase.table("members").delete().eq("username", username).execute()
        return {"success": True, "message": f"ユーザー '{username}' を削除しました"}
    except Exception as e:
        print(f"Error deleting user {username}: {e}")
        return {"success": False, "message": "ユーザーの削除に失敗しました"}


@app.post("/api/admin/users/update")
def update_user_by_admin(data: AdminUserUpdateRequest):
    if not supabase:
        return DB_ERROR_RESPONSE

    try:
        update_data: Dict = {}
        string_field_map = {
            "furigana": data.furigana,
            "class": data.member_class,
            "course": data.course,
            "number": data.number,
            "gender": data.gender,
            "line": data.line,
            "multi": data.multi,
            "instrument": data.instrument,
        }
        for column, value in string_field_map.items():
            if value is not None:
                update_data[column] = value.strip()

        if data.grade is not None:
            update_data["grade"] = data.grade
        if data.dormitory is not None:
            update_data["dormitory"] = data.dormitory
            update_data["room"] = data.room if data.dormitory else None
            update_data["single"] = bool(data.single) if data.dormitory else False
        else:
            if data.room is not None:
                update_data["room"] = data.room
            if data.single is not None:
                update_data["single"] = data.single

        if not update_data:
            return {"success": False, "message": "更新対象のデータがありません"}

        update_data["update"] = date.today().isoformat()
        supabase.table("members").update(update_data).eq("username", data.username.strip()).execute()
        return {"success": True, "message": f"ユーザー '{data.username}' の情報を更新しました"}
    except Exception as e:
        print(f"Error updating user {data.username}: {e}")
        return {"success": False, "message": "ユーザー情報の更新に失敗しました"}
