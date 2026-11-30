"""routine.md の読み書きと予定日の計算。routine-view と routine-done が使う（標準ライブラリだけ）。"""

from __future__ import annotations

import calendar
import os
import re
import tempfile
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

WEEKDAYS = "月火水木金土日"
KEEP_LOGS = 30
ID_RE = re.compile(r"r[1-9][0-9]*")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class RoutineError(Exception):
    """ユーザーに見せるエラー。"""


@dataclass
class Row:
    line_no: int  # routine.md の行番号（0 始まり）
    cells: dict[str, str]


@dataclass
class State:
    scheduled_today: bool = False
    done_today: bool = False
    overdue_days: int = 0  # 0 なら超過していない
    next_date: date | None = None  # 今日より後の、次の予定日
    error: str = ""

    @property
    def group(self) -> str:
        if self.error:
            return "error"
        if self.scheduled_today:
            return "today"
        return "overdue" if self.overdue_days else "other"


def split_row(line: str) -> list[str]:
    # 端の | は 1 つだけ外す（`||` で終わる行の、空の last を落とさないため）
    return [c.strip() for c in line.strip().removeprefix("|").removesuffix("|").split("|")]


def parse(md: str) -> list[Row]:
    """ファイル内の最初のテーブルの行を返す。"""
    headers: list[str] = []
    rows = []
    for i, line in enumerate(md.split("\n")):
        if not line.lstrip().startswith("|"):
            if headers:
                break
            continue
        cells = split_row(line)
        if not headers:
            headers = [c.lower() for c in cells]
        elif not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            rows.append(Row(i, dict(zip(headers, cells))))
    return rows


def parse_date(s: str) -> date | None:
    """YYYY-MM-DD を読む。空と - は None。"""
    if s in ("", "-"):
        return None
    if not DATE_RE.fullmatch(s):
        raise RoutineError(f"日付を解釈できません: {s}")
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise RoutineError(f"日付を解釈できません: {s}") from None


def is_scheduled(when: str, day: date) -> bool:
    """day が when（毎日 / 月,木 / 毎月25日）の予定日か。"""
    if when == "毎日":
        return True
    if m := re.fullmatch(r"毎月([0-9]{1,2})日", when):
        n = int(m[1])
        if 1 <= n <= 31:
            # その月に無い日は月末に読み替える
            return day.day == min(n, calendar.monthrange(day.year, day.month)[1])
    else:
        names = [w.strip() for w in re.split("[,、]", when)]
        if all(len(w) == 1 and w in WEEKDAYS for w in names):
            return WEEKDAYS[day.weekday()] in names
    raise RoutineError(f"when を解釈できません: {when}")


def next_scheduled(when: str, after: date) -> date:
    """after より後の、最初の予定日。"""
    day = after + timedelta(days=1)
    while not is_scheduled(when, day):
        day += timedelta(days=1)
    return day


def evaluate(cells: dict[str, str], today: date) -> State:
    try:
        when = cells.get("when", "")
        if not ID_RE.fullmatch(cells.get("id", "")):
            raise RoutineError(f"id が r1 の形ではありません: {cells.get('id', '')}")
        start, last = parse_date(cells.get("start", "")), parse_date(cells.get("last", ""))
        if last and last > today:
            raise RoutineError(f"last が未来です: {last}")
        started = start is None or start <= today
        eve = start - timedelta(days=1) if start else None
        state = State(
            scheduled_today=is_scheduled(when, today) and started,
            done_today=last == today,
            next_date=next_scheduled(when, max(today, eve or today)),
        )
        # last が start より前（再開した routine など）なら start から数える。どちらも無ければ超過は無い
        base = max((d for d in (last, eve) if d), default=None)
        if base:
            state.overdue_days = max(0, (today - next_scheduled(when, base)).days)
        return state
    except (RoutineError, OverflowError) as e:
        return State(error=str(e))


def routine_dir(data_dir: Path, rid: str) -> Path | None:
    """routines/<id>-<slug>/ を返す。無ければ None。"""
    dirs = sorted(p for p in (data_dir / "routines").glob(f"{rid}-*") if p.is_dir())
    if len(dirs) > 1:
        raise RoutineError(f"{rid} のディレクトリが複数あります: {', '.join(p.name for p in dirs)}")
    return dirs[0] if dirs else None


def prune_logs(log_dir: Path, today: date, keep: int = KEEP_LOGS) -> list[Path]:
    """新しい keep 件を残して古い記録を消す。YYYY-MM-DD.md 以外と、今日の記録は消さない。"""
    logs = []
    for p in log_dir.iterdir():
        if p.suffix != ".md" or not DATE_RE.fullmatch(p.stem) or not p.is_file():
            continue
        try:
            logs.append((date.fromisoformat(p.stem), p))
        except ValueError:
            continue
    logs.sort(reverse=True)
    removed = [p for d, p in logs[keep:] if d != today]
    for p in removed:
        p.unlink()
    return removed


def set_last(text: str, row: Row, today: date) -> str:
    """row の last だけを today にした routine.md の全文を返す。"""
    if "last" not in row.cells:
        raise RoutineError("last の列がありません")
    lines = text.split("\n")
    line = lines[row.line_no]
    # last の列の前後にある | の位置から、セルの中身だけを置き換える
    col = list(row.cells).index("last")
    bars = [i for i, c in enumerate(line) if c == "|"]
    begin = bars[col] + 1
    end = bars[col + 1] if col + 1 < len(bars) else len(line.rstrip("\r"))
    lines[row.line_no] = f"{line[:begin]} {today} {line[end:]}"
    return "\n".join(lines)


def write_atomic(path: Path, text: str) -> None:
    path = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".routine-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def mark_done(data_dir: Path, rid: str, today: date) -> Path | None:
    """rid を今日済みにする。template があれば今日の記録のパスを返す。"""
    path = data_dir / "routine.md"
    if not path.is_file():
        raise RoutineError(f"{path} がありません")
    text = path.read_bytes().decode("utf-8")  # 改行コードを変えずに書き戻すため
    rows = [r for r in parse(text) if r.cells.get("id") == rid]
    if not ID_RE.fullmatch(rid) or not rows:
        raise RoutineError(f"{rid} は {path} にありません")
    if len(rows) > 1:
        raise RoutineError(f"{rid} が {path} に複数あります")
    new_text = set_last(text, rows[0], today)

    # ここまでは何も変えていない。記録を作れなければ last も変えない
    log = None
    rdir = routine_dir(data_dir, rid)
    if rdir and (rdir / "template.md").is_file():
        body = (rdir / "template.md").read_bytes()
        log = rdir / "log" / f"{today}.md"
        log.parent.mkdir(exist_ok=True)
        try:
            with log.open("xb") as f:
                f.write(body)
        except FileExistsError:
            pass  # 同じ日の 2 回目。書いた記録を残す
    if new_text != text:
        write_atomic(path, new_text)
    if log:
        prune_logs(log.parent, today)
    return log
