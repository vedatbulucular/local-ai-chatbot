# =============================================================
# db_utils.py — Veritabanı Yardımcı Fonksiyonları
# Tüm SQL operasyonları bu modülde yönetilir.
# Bağlantı bilgisi config.py üzerinden alınır.
# =============================================================

import pyodbc
from config import DB_CONN_STR


def get_db_connection() -> pyodbc.Connection:
    """Yeni bir MSSQL bağlantısı açıp döner."""
    return pyodbc.connect(DB_CONN_STR)


def create_new_session(conn: pyodbc.Connection) -> int:
    """Yeni bir sohbet oturumu oluşturur; boş (mesajsız) eski oturumları temizler.
    Yeni oturumun SessionID'sini döner."""
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM ChatSessions WHERE SessionID NOT IN "
        "(SELECT DISTINCT SessionID FROM ChatMessages)"
    )
    cursor.execute(
        "INSERT INTO ChatSessions (IsActive) OUTPUT INSERTED.SessionID VALUES (1)"
    )
    session_id = cursor.fetchone()[0]
    conn.commit()
    return session_id


def get_active_sessions(conn: pyodbc.Connection) -> list:
    """Mesajı olan aktif oturumları en yeniden eskiye döner."""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT DISTINCT s.SessionID, s.StartedAt, s.Title
        FROM ChatSessions s
        INNER JOIN ChatMessages m ON s.SessionID = m.SessionID
        WHERE s.IsActive = 1
        ORDER BY s.StartedAt DESC
    """)
    return cursor.fetchall()


def load_session_messages(conn: pyodbc.Connection, session_id: int) -> list:
    """Belirli bir oturumun mesajlarını kronolojik sırayla döner.
    Her eleman {'role': ..., 'content': ...} formatındadır."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT SenderType, MessageContent FROM ChatMessages "
        "WHERE SessionID = ? ORDER BY CreatedAt ASC",
        (session_id,)
    )
    rows = cursor.fetchall()
    return [
        {"role": "user" if r.SenderType == "User" else "assistant",
         "content": r.MessageContent}
        for r in rows
    ]


def delete_session(conn: pyodbc.Connection, session_id: int) -> None:
    """Bir oturumu ve ona ait tüm mesajları veritabanından siler."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM ChatMessages WHERE SessionID = ?", (session_id,))
    cursor.execute("DELETE FROM ChatSessions WHERE SessionID = ?", (session_id,))
    conn.commit()


def insert_message(conn: pyodbc.Connection, session_id: int,
                   sender: str, content: str) -> None:
    """sp_InsertMessage stored proc'u aracılığıyla mesaj kaydeder.
    sender: 'User' veya 'Assistant'"""
    cursor = conn.cursor()
    cursor.execute(
        "{CALL sp_InsertMessage (?, ?, ?)}",
        (session_id, sender, content)
    )
    conn.commit()


def update_session_title(conn: pyodbc.Connection, session_id: int, title: str) -> None:
    """Bir oturumun başlığını günceller."""
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE ChatSessions SET Title = ? WHERE SessionID = ?",
        (title, session_id)
    )
    conn.commit()
