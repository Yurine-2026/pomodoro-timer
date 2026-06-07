"""
🍅 桌面番茄钟 - Desktop Pomodoro Timer
A beautiful, feature-rich Pomodoro timer built with Python & customtkinter.
"""

import customtkinter as ctk
import time
import math
import threading
import winsound
import json
import os
from datetime import datetime, date
from tkinter import messagebox
from dataclasses import dataclass, asdict
from typing import Optional

# ── Configuration ──────────────────────────────────────────────────────────────

APP_NAME = "🍅 番茄钟"
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".pomodoro_data.json")

# Default durations (in seconds)
DEFAULT_WORK_MIN = 25
DEFAULT_SHORT_BREAK_MIN = 5
DEFAULT_LONG_BREAK_MIN = 15
DEFAULT_SESSIONS_BEFORE_LONG = 4

# Appearance
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")

# ── Data Model ─────────────────────────────────────────────────────────────────

@dataclass
class Task:
    text: str
    done: bool = False
    created_at: str = ""

    def to_dict(self):
        return {"text": self.text, "done": self.done, "created_at": self.created_at}

    @classmethod
    def from_dict(cls, d):
        return cls(text=d["text"], done=d.get("done", False), created_at=d.get("created_at", ""))


@dataclass
class DayStats:
    date_str: str
    completed_sessions: int = 0
    total_focus_minutes: int = 0


class PomodoroData:
    """Persistent data store for tasks and statistics."""

    def __init__(self, filepath: str = DATA_FILE):
        self.filepath = filepath
        self.tasks: list[Task] = []
        self.stats: dict[str, DayStats] = {}  # date_str -> DayStats
        self._load()

    def _load(self):
        if not os.path.exists(self.filepath):
            return
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.tasks = [Task.from_dict(t) for t in raw.get("tasks", [])]
            for ds in raw.get("stats", []):
                s = DayStats(**ds)
                self.stats[s.date_str] = s
        except (json.JSONDecodeError, KeyError, TypeError):
            self.tasks = []
            self.stats = {}

    def save(self):
        raw = {
            "tasks": [t.to_dict() for t in self.tasks],
            "stats": [asdict(s) for s in self.stats.values()],
        }
        try:
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(raw, f, ensure_ascii=False, indent=2)
        except OSError:
            pass  # silently fail if file can't be written

    def add_task(self, text: str):
        self.tasks.append(Task(text=text, created_at=datetime.now().isoformat()))
        self.save()

    def toggle_task(self, index: int):
        if 0 <= index < len(self.tasks):
            self.tasks[index].done = not self.tasks[index].done
            self.save()

    def delete_task(self, index: int):
        if 0 <= index < len(self.tasks):
            self.tasks.pop(index)
            self.save()

    def record_session(self, minutes: int):
        today = date.today().isoformat()
        if today not in self.stats:
            self.stats[today] = DayStats(date_str=today)
        self.stats[today].completed_sessions += 1
        self.stats[today].total_focus_minutes += minutes
        self.save()

    def today_stats(self) -> DayStats:
        today = date.today().isoformat()
        if today not in self.stats:
            self.stats[today] = DayStats(date_str=today)
        return self.stats[today]


# ── Circular Progress Widget ───────────────────────────────────────────────────

class CircularProgress(ctk.CTkCanvas):
    """A canvas-based circular progress indicator with centered time text."""

    def __init__(self, master, size: int = 260, **kwargs):
        super().__init__(
            master,
            width=size,
            height=size,
            bg=kwargs.pop("bg", "#1a1a2e"),
            highlightthickness=0,
            **kwargs,
        )
        self.size = size
        self.center = size // 2
        self.radius = size // 2 - 20
        self.line_width = 12
        self.progress = 1.0  # 0.0 to 1.0

        # Colors
        self.track_color = "#2d2d44"
        self.progress_color = "#4ade80"

        # Text IDs for updating
        self._time_text_id = None
        self._phase_text_id = None

        self._draw_track()
        self._draw_text()

    def _draw_track(self):
        """Draw the background track (full circle)."""
        self.delete("track")
        self.create_arc(
            self.center - self.radius,
            self.center - self.radius,
            self.center + self.radius,
            self.center + self.radius,
            start=90,
            extent=360,
            outline=self.track_color,
            width=self.line_width,
            style="arc",
            tag="track",
        )

    def _draw_text(self):
        """Draw centered time text on canvas."""
        self._time_text_id = self.create_text(
            self.center,
            self.center - 8,
            text="25:00",
            font=("Segoe UI", 52, "bold"),
            fill="#e2e8f0",
            anchor="center",
            tag="time_text",
        )
        self._phase_text_id = self.create_text(
            self.center,
            self.center + 40,
            text="",
            font=("Segoe UI", 14),
            fill="#94a3b8",
            anchor="center",
            tag="phase_text",
        )

    def set_time(self, text: str):
        """Update the center time display."""
        self.itemconfig(self._time_text_id, text=text)

    def set_phase(self, text: str, color: str = "#94a3b8"):
        """Update the phase label below the time."""
        self.itemconfig(self._phase_text_id, text=text, fill=color)

    def set_progress(self, value: float):
        """Set progress from 0.0 to 1.0."""
        self.progress = max(0.0, min(1.0, value))
        self.delete("progress")
        if self.progress > 0:
            extent = 360 * self.progress
            # Interpolate color: green -> yellow -> red
            if self.progress > 0.5:
                r = int(74 + (181 * (1 - self.progress) * 2))
                g = int(222 * (self.progress - 0.5) * 2 + 184 * (1 - (self.progress - 0.5) * 2))
                color = f"#{r:02x}{g:02x}80"
            else:
                ratio = self.progress / 0.5
                r = int(74 + (255 - 74) * (1 - ratio))
                g = int(222 - (222 - 200) * (1 - ratio))
                color = f"#{r:02x}{g:02x:02x}80"

            self.progress_color = color
            self.create_arc(
                self.center - self.radius,
                self.center - self.radius,
                self.center + self.radius,
                self.center + self.radius,
                start=90,
                extent=-extent,  # clockwise
                outline=self.progress_color,
                width=self.line_width,
                style="arc",
                tag="progress",
            )


# ── Main Application ───────────────────────────────────────────────────────────

class PomodoroTimer(ctk.CTk):
    def __init__(self):
        super().__init__()

        # ── Data ──
        self.data = PomodoroData()

        # ── Timer State ──
        self.work_min = DEFAULT_WORK_MIN
        self.short_break_min = DEFAULT_SHORT_BREAK_MIN
        self.long_break_min = DEFAULT_LONG_BREAK_MIN
        self.sessions_before_long = DEFAULT_SESSIONS_BEFORE_LONG
        self.current_session = 0  # completed focus sessions in current cycle
        self.is_work = True
        self.running = False
        self.paused = False
        self.remaining = self.work_min * 60
        self.total_time = self.work_min * 60
        self.timer_thread: Optional[threading.Thread] = None
        self.session_timer_start: Optional[float] = None

        # ── Window Setup ──
        self.title(APP_NAME)
        self.geometry("520x680")
        self.minsize(480, 620)
        self.resizable(True, True)

        # Center on screen
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"+{(sw-w)//2}+{(sh-h)//2}")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # ── Build UI ──
        self._build_ui()
        self._update_display()
        self._refresh_task_list()
        self._refresh_stats()

    # ──────────────────────────────────────────────────────────────────────────
    # UI Build
    # ──────────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        """Construct the entire UI."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)  # header
        self.grid_rowconfigure(1, weight=1)  # timer + controls
        self.grid_rowconfigure(2, weight=0)  # stats
        self.grid_rowconfigure(3, weight=1)  # tasks

        # ── Header ──
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=20, pady=(20, 0))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text="🍅 番茄钟",
            font=ctk.CTkFont(size=28, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        # Settings button
        self.settings_btn = ctk.CTkButton(
            header,
            text="⚙",
            width=40,
            height=40,
            font=ctk.CTkFont(size=20),
            corner_radius=20,
            fg_color="#2d2d44",
            hover_color="#3d3d55",
            command=self._open_settings,
        )
        self.settings_btn.grid(row=0, column=1, sticky="e", padx=(10, 0))

        # ── Timer Area ──
        timer_frame = ctk.CTkFrame(self, fg_color="transparent")
        timer_frame.grid(row=1, column=0, sticky="nsew", padx=20, pady=10)
        timer_frame.grid_columnconfigure(0, weight=1)
        timer_frame.grid_rowconfigure(2, weight=1)  # canvas row expands

        # Status label
        self.status_label = ctk.CTkLabel(
            timer_frame,
            text="专注时间",
            font=ctk.CTkFont(size=16),
            text_color="#94a3b8",
        )
        self.status_label.grid(row=0, column=0, pady=(10, 2))

        # Session indicator
        self.session_indicator = ctk.CTkLabel(
            timer_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#64748b",
        )
        self.session_indicator.grid(row=1, column=0, pady=(0, 5))

        # Circular progress (with built-in time text via canvas)
        self.progress_canvas = CircularProgress(timer_frame, size=240)
        self.progress_canvas.grid(row=2, column=0, pady=5)

        # ── Controls ──
        controls = ctk.CTkFrame(timer_frame, fg_color="transparent")
        controls.grid(row=3, column=0, pady=(10, 10))
        controls.grid_columnconfigure((0, 1, 2), weight=1)

        self.start_btn = ctk.CTkButton(
            controls,
            text="▶ 开始",
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color="#4ade80",
            hover_color="#22c55e",
            text_color="#0f172a",
            width=120,
            height=44,
            corner_radius=22,
            command=self._toggle_start,
        )
        self.start_btn.grid(row=0, column=0, padx=5)

        self.reset_btn = ctk.CTkButton(
            controls,
            text="↺ 重置",
            font=ctk.CTkFont(size=14),
            fg_color="#2d2d44",
            hover_color="#3d3d55",
            width=100,
            height=44,
            corner_radius=22,
            command=self._reset,
            state="disabled",
        )
        self.reset_btn.grid(row=0, column=1, padx=5)

        self.skip_btn = ctk.CTkButton(
            controls,
            text="⏭ 跳过",
            font=ctk.CTkFont(size=14),
            fg_color="#2d2d44",
            hover_color="#3d3d55",
            width=100,
            height=44,
            corner_radius=22,
            command=self._skip_phase,
            state="disabled",
        )
        self.skip_btn.grid(row=0, column=2, padx=5)

        # ── Stats Bar ──
        stats_frame = ctk.CTkFrame(self, fg_color="#1e1e36", corner_radius=12)
        stats_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=(5, 5))
        stats_frame.grid_columnconfigure((0, 1), weight=1)

        self.stats_sessions_label = ctk.CTkLabel(
            stats_frame,
            text="今日完成: 0 个番茄",
            font=ctk.CTkFont(size=13),
            text_color="#94a3b8",
        )
        self.stats_sessions_label.grid(row=0, column=0, padx=15, pady=10, sticky="w")

        self.stats_minutes_label = ctk.CTkLabel(
            stats_frame,
            text="专注: 0 分钟",
            font=ctk.CTkFont(size=13),
            text_color="#94a3b8",
        )
        self.stats_minutes_label.grid(row=0, column=1, padx=15, pady=10, sticky="e")

        # ── Task Section ──
        task_section = ctk.CTkFrame(self, fg_color="transparent")
        task_section.grid(row=3, column=0, sticky="nsew", padx=20, pady=(5, 20))
        task_section.grid_columnconfigure(0, weight=1)
        task_section.grid_rowconfigure(1, weight=1)

        # Task header
        task_header = ctk.CTkFrame(task_section, fg_color="transparent")
        task_header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        task_header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            task_header,
            text="📋 任务列表",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        self.task_count_label = ctk.CTkLabel(
            task_header,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#64748b",
        )
        self.task_count_label.grid(row=0, column=1, sticky="e")

        # Task input
        input_frame = ctk.CTkFrame(task_section, fg_color="transparent")
        input_frame.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        input_frame.grid_columnconfigure(0, weight=1)

        self.task_entry = ctk.CTkEntry(
            input_frame,
            placeholder_text="添加新任务...",
            font=ctk.CTkFont(size=14),
            height=38,
            corner_radius=10,
        )
        self.task_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.task_entry.bind("<Return>", lambda e: self._add_task())

        self.add_task_btn = ctk.CTkButton(
            input_frame,
            text="＋",
            width=40,
            height=38,
            font=ctk.CTkFont(size=18, weight="bold"),
            corner_radius=10,
            fg_color="#4ade80",
            hover_color="#22c55e",
            text_color="#0f172a",
            command=self._add_task,
        )
        self.add_task_btn.grid(row=0, column=1)

        # Task scrollable list
        self.task_scroll = ctk.CTkScrollableFrame(
            task_section,
            fg_color="#1e1e36",
            corner_radius=12,
            height=150,
        )
        self.task_scroll.grid(row=2, column=0, sticky="nsew")
        self.task_scroll.grid_columnconfigure(0, weight=1)

    # ──────────────────────────────────────────────────────────────────────────
    # Timer Logic
    # ──────────────────────────────────────────────────────────────────────────

    def _get_current_duration(self) -> int:
        """Return total seconds for the current phase."""
        if self.is_work:
            return self.work_min * 60
        # It's a break
        if self.current_session > 0 and self.current_session % self.sessions_before_long == 0:
            return self.long_break_min * 60
        return self.short_break_min * 60

    def _get_phase_name(self) -> str:
        if self.is_work:
            return "专注时间"
        if self.current_session > 0 and self.current_session % self.sessions_before_long == 0:
            return "长休息 🧘"
        return "短休息 ☕"

    def _toggle_start(self):
        if self.running and not self.paused:
            self._pause()
        elif self.running and self.paused:
            self._resume()
        else:
            self._start()

    def _start(self):
        self.running = True
        self.paused = False
        self.remaining = self._get_current_duration()
        self.total_time = self.remaining
        self.session_timer_start = time.time()
        self.start_btn.configure(text="⏸ 暂停", fg_color="#fbbf24", hover_color="#f59e0b", text_color="#0f172a")
        self.reset_btn.configure(state="normal")
        self.skip_btn.configure(state="normal")
        self._start_timer_thread()

    def _pause(self):
        self.paused = True
        self.start_btn.configure(text="▶ 继续", fg_color="#4ade80", hover_color="#22c55e", text_color="#0f172a")
        self._update_display()

    def _resume(self):
        self.paused = False
        self.start_btn.configure(text="⏸ 暂停", fg_color="#fbbf24", hover_color="#f59e0b", text_color="#0f172a")
        self._start_timer_thread()

    def _reset(self):
        self.running = False
        self.paused = False
        self.remaining = self._get_current_duration()
        self.total_time = self.remaining
        self.session_timer_start = None
        self.start_btn.configure(text="▶ 开始", fg_color="#4ade80", hover_color="#22c55e", text_color="#0f172a")
        self.reset_btn.configure(state="disabled")
        self.skip_btn.configure(state="disabled")
        self.progress_canvas.set_progress(1.0)
        self._update_display()

    def _skip_phase(self):
        self.running = False
        self.paused = False
        self.session_timer_start = None
        # Force end of current phase
        self._on_timer_complete()

    def _start_timer_thread(self):
        def tick():
            while self.running and self.paused is False and self.remaining > 0:
                time.sleep(0.2)
                if not self.running or self.paused:
                    return
                self.remaining -= 0.2
                self.after(0, self._update_display)

            if self.running and not self.paused and self.remaining <= 0:
                self.after(0, self._on_timer_complete)

        # Cancel existing thread
        self.timer_thread = threading.Thread(target=tick, daemon=True)
        self.timer_thread.start()

    def _on_timer_complete(self):
        """Called when the current timer reaches zero."""
        self.running = False
        self.paused = False
        self.start_btn.configure(text="▶ 开始", fg_color="#4ade80", hover_color="#22c55e", text_color="#0f172a")
        self.reset_btn.configure(state="disabled")
        self.skip_btn.configure(state="disabled")

        # Play notification sound
        self._play_notification()

        if self.is_work:
            # Completed a focus session
            self.current_session += 1
            focus_minutes = int(self.total_time / 60)
            self.data.record_session(focus_minutes)
            self._refresh_stats()

            # Show completion dialog
            self._show_completion_popup(f"🎉 专注完成！\n已完成 {self.current_session} 个番茄")

            # Switch to break
            self.is_work = False
        else:
            # Break is over, back to work
            self._show_completion_popup("休息结束，开始新的专注吧！")
            self.is_work = True

        self.remaining = self._get_current_duration()
        self.total_time = self.remaining
        self._update_display()
        self._update_session_indicator()

    def _play_notification(self):
        """Play a notification sound."""
        try:
            winsound.Beep(880, 300)
            self.after(400, lambda: winsound.Beep(1100, 300))
            self.after(800, lambda: winsound.Beep(1320, 400))
        except Exception:
            pass  # Sound not available

    def _show_completion_popup(self, message: str):
        """Show a notification popup."""
        top = ctk.CTkToplevel(self)
        top.title("🍅 番茄钟")
        top.geometry("320x200")
        top.resizable(False, False)
        top.attributes("-topmost", True)
        top.transient(self)
        top.grab_set()

        # Center relative to parent
        x = self.winfo_x() + (self.winfo_width() - 320) // 2
        y = self.winfo_y() + (self.winfo_height() - 200) // 2
        top.geometry(f"+{x}+{y}")

        ctk.CTkLabel(
            top,
            text=message,
            font=ctk.CTkFont(size=18, weight="bold"),
            wraplength=280,
        ).pack(expand=True, pady=(30, 10))

        ctk.CTkButton(
            top,
            text="好的 👍",
            font=ctk.CTkFont(size=14),
            fg_color="#4ade80",
            hover_color="#22c55e",
            text_color="#0f172a",
            width=120,
            height=36,
            corner_radius=18,
            command=top.destroy,
        ).pack(pady=(10, 20))

        top.after(5000, lambda: top.destroy() if top.winfo_exists() else None)

    # ──────────────────────────────────────────────────────────────────────────
    # Display Updates
    # ──────────────────────────────────────────────────────────────────────────

    def _update_display(self):
        """Refresh the timer display."""
        mins = int(self.remaining // 60)
        secs = int(self.remaining % 60)
        time_str = f"{mins:02d}:{secs:02d}"
        self.progress_canvas.set_time(time_str)

        if self.total_time > 0:
            progress = self.remaining / self.total_time
        else:
            progress = 0
        self.progress_canvas.set_progress(progress)

        # Phase text on canvas
        if self.is_work:
            self.progress_canvas.set_phase("🍅 专注中", "#4ade80")
        else:
            self.progress_canvas.set_phase("☕ 休息中", "#60a5fa")

        self.status_label.configure(text=self._get_phase_name())
        self._update_session_indicator()

    def _update_session_indicator(self):
        """Show progress dots for the current cycle."""
        pos = self.current_session % self.sessions_before_long
        dots = ""
        for i in range(self.sessions_before_long):
            if i < pos:
                dots += "● "
            elif i == pos and self.is_work:
                dots += "○ "
            else:
                dots += "○ "
        self.session_indicator.configure(text=f"[ {dots.strip()} ]  第 {self.current_session + 1} 个番茄")

    def _refresh_stats(self):
        stats = self.data.today_stats()
        self.stats_sessions_label.configure(text=f"今日完成: {stats.completed_sessions} 个番茄")
        self.stats_minutes_label.configure(text=f"专注: {stats.total_focus_minutes} 分钟")

    # ──────────────────────────────────────────────────────────────────────────
    # Task Management
    # ──────────────────────────────────────────────────────────────────────────

    def _add_task(self):
        text = self.task_entry.get().strip()
        if not text:
            return
        self.data.add_task(text)
        self.task_entry.delete(0, "end")
        self._refresh_task_list()

    def _refresh_task_list(self):
        # Clear existing
        for widget in self.task_scroll.winfo_children():
            widget.destroy()

        tasks = self.data.tasks
        self.task_count_label.configure(text=f"{len(tasks)} 项")

        if not tasks:
            empty = ctk.CTkLabel(
                self.task_scroll,
                text="还没有任务，添加一个开始吧 ✨",
                font=ctk.CTkFont(size=13),
                text_color="#64748b",
            )
            empty.grid(row=0, column=0, pady=20)
            return

        for i, task in enumerate(tasks):
            self._create_task_row(i, task)

    def _create_task_row(self, index: int, task: Task):
        row = ctk.CTkFrame(self.task_scroll, fg_color="transparent")
        row.grid(row=index, column=0, sticky="ew", pady=2)
        row.grid_columnconfigure(1, weight=1)

        # Checkbox (done toggle)
        check_text = "✅" if task.done else "⬜"
        check_btn = ctk.CTkButton(
            row,
            text=check_text,
            width=36,
            height=30,
            font=ctk.CTkFont(size=14),
            fg_color="transparent",
            hover_color="#2d2d44",
            command=lambda i=index: self._toggle_task(i),
        )
        check_btn.grid(row=0, column=0, padx=(0, 5))

        # Task text
        text_color = "#64748b" if task.done else "#e2e8f0"
        text_decoration = "overstrike" if task.done else None
        task_label = ctk.CTkLabel(
            row,
            text=task.text,
            font=ctk.CTkFont(size=14),
            text_color=text_color,
            anchor="w",
        )
        task_label.grid(row=0, column=1, sticky="ew", padx=(0, 5))
        # Click label to toggle
        task_label.bind("<Button-1>", lambda e, i=index: self._toggle_task(i))

        # Delete button
        del_btn = ctk.CTkButton(
            row,
            text="✕",
            width=30,
            height=30,
            font=ctk.CTkFont(size=12),
            fg_color="transparent",
            hover_color="#3d1f1f",
            text_color="#ef4444",
            command=lambda i=index: self._delete_task(i),
        )
        del_btn.grid(row=0, column=2)

    def _toggle_task(self, index: int):
        self.data.toggle_task(index)
        self._refresh_task_list()

    def _delete_task(self, index: int):
        self.data.delete_task(index)
        self._refresh_task_list()

    # ──────────────────────────────────────────────────────────────────────────
    # Settings Dialog
    # ──────────────────────────────────────────────────────────────────────────

    def _open_settings(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("⚙ 设置")
        dialog.geometry("400x380")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        x = self.winfo_x() + (self.winfo_width() - 400) // 2
        y = self.winfo_y() + (self.winfo_height() - 380) // 2
        dialog.geometry(f"+{x}+{y}")

        ctk.CTkLabel(
            dialog,
            text="⚙ 番茄钟设置",
            font=ctk.CTkFont(size=20, weight="bold"),
        ).pack(pady=(20, 15))

        settings_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        settings_frame.pack(padx=30, fill="both", expand=True)
        settings_frame.grid_columnconfigure(1, weight=1)

        fields = [
            ("专注时间 (分钟)", "work", self.work_min),
            ("短休息 (分钟)", "short", self.short_break_min),
            ("长休息 (分钟)", "long", self.long_break_min),
            ("长休息间隔 (轮次)", "sessions", self.sessions_before_long),
        ]

        entries = {}
        for i, (label, key, default) in enumerate(fields):
            ctk.CTkLabel(
                settings_frame,
                text=label,
                font=ctk.CTkFont(size=14),
                text_color="#94a3b8",
            ).grid(row=i, column=0, sticky="w", pady=10, padx=(0, 15))

            entry = ctk.CTkEntry(
                settings_frame,
                font=ctk.CTkFont(size=14),
                width=80,
                height=36,
                corner_radius=8,
                justify="center",
            )
            entry.insert(0, str(default))
            entry.grid(row=i, column=1, sticky="e")
            entries[key] = entry

        def save_settings():
            try:
                new_work = int(entries["work"].get())
                new_short = int(entries["short"].get())
                new_long = int(entries["long"].get())
                new_sessions = int(entries["sessions"].get())

                if new_work < 1 or new_short < 1 or new_long < 1 or new_sessions < 1:
                    raise ValueError

                in_progress = self.running
                was_paused = self.paused
                was_work = self.is_work

                self.work_min = new_work
                self.short_break_min = new_short
                self.long_break_min = new_long
                self.sessions_before_long = new_sessions

                # Only reset if not currently running
                if not in_progress:
                    self.remaining = self._get_current_duration()
                    self.total_time = self.remaining
                    self._update_display()
                elif was_paused:
                    self.remaining = self._get_current_duration()
                    self.total_time = self.remaining
                    self._update_display()
                # If running, changes take effect next phase

                dialog.destroy()
            except ValueError:
                messagebox.showwarning("输入错误", "请输入有效的正整数！")

        ctk.CTkButton(
            dialog,
            text="保存",
            font=ctk.CTkFont(size=15, weight="bold"),
            fg_color="#4ade80",
            hover_color="#22c55e",
            text_color="#0f172a",
            width=120,
            height=40,
            corner_radius=20,
            command=save_settings,
        ).pack(pady=(15, 20))

    # ──────────────────────────────────────────────────────────────────────────
    # Window Events
    # ──────────────────────────────────────────────────────────────────────────

    def _on_close(self):
        """Handle window close — minimize to tray-ish or just quit."""
        if self.running:
            result = messagebox.askyesno(
                "番茄钟",
                "计时器正在运行，确定要退出吗？",
                icon="warning",
            )
            if not result:
                return
        self.data.save()
        self.destroy()

    def run(self):
        self.mainloop()


# ── Entry Point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = PomodoroTimer()
    app.run()
