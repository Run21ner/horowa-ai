"""
main_GUI.py — HOROWA AI Main GUI Shell (redesigned, responsive)
Icon sidebar + embedded panels for Chat, Models, Settings.

Redesign notes:
- Window has a real minsize and every panel uses grid weights, so the
  whole app reflows cleanly from small laptop screens to ultrawide.
- The floating "mode badge" now lives inside a proper header bar
  (grid row) instead of `.place()`, so it never overlaps content.
- Sidebar auto-collapses to icon-rail under BP_COMPACT width.
"""

import os
import tkinter as tk
import traceback
import customtkinter as ctk

from manager import (
    load_config, save_config, append_message,
    create_chat, load_chat, list_chats, _chat_path,
    rename_chat, engine_present, get_voice_mode
)
from design_tokens import (
    BG, SURFACE, SURFACE_2, BORDER, CYAN, GREEN, TEXT_HI, TEXT_MED, TEXT_LOW, RED,
    font, SP_MD, SP_LG, SP_XL, R_LG, MIN_WIDTH, MIN_HEIGHT, BP_COMPACT
)
from .sidebar import IconSidebar
from .chat_panel import ChatPanel
from .models_panel import ModelsPanel
from .settings_panel import SettingsPanel
from toast import ToastManager
from status_indicator import StatusIndicator, READY, OFFLINE, LISTENING, SPEAKING, PROCESSING, ERROR
from gui.download_panel import DownloadsPanel


class HorowaGUI(ctk.CTk):
    def __init__(self, on_input_callback,
                 on_toggle_mic, on_toggle_speaker,
                 on_toggle_mode, on_toggle_hotword,
                 on_restart=None):
        super().__init__()
        self.on_input_callback = on_input_callback
        self.on_toggle_mic = on_toggle_mic
        self.on_toggle_speaker = on_toggle_speaker
        self.on_toggle_mode = on_toggle_mode
        self.on_toggle_hotword = on_toggle_hotword
        self.on_restart = on_restart

        self.mic_on = True
        self.speaker_on = True
        self.hotword_on = True
        self._mode = "OFFLINE"
        self._voice_mode = False
        self._current_chat_id = None
        self._current_panel = "chat"
        self._compact = False
        self._resize_job = None      # debounce resize events
        self._last_stable_width = None

        ctk.set_appearance_mode("dark")
        ctk.set_widget_scaling(1.0)
        self.title("HOROWA AI")
        self.geometry("1180x780")
        self.minsize(MIN_WIDTH, MIN_HEIGHT)     # never lets content clip
        self.configure(fg_color=BG)

        self._build()
        self.bind("<Configure>", self._on_resize)
        self._install_tcl_bgerror_filter()

        self.toasts = ToastManager(self)
        self.downloads = DownloadsPanel(self)

        if not list_chats():
            self._new_chat()

    # ═══════════════════════════════════════════════════════
    #  TK CALLBACK EXCEPTION HANDLING
    # ═══════════════════════════════════════════════════════
    #
    # CTkTextbox wires its internal scrollbar's bound `.set` method to
    # the underlying Tk Text widget as yscrollcommand. Tkinter registers
    # that as a Tcl command named after id(bound_method) (the numeric
    # strings you see in "invalid command name '<id>'" errors). When a
    # chat bubble's CTkTextbox is destroyed mid chat-switch, that Tcl
    # command is unregistered — but the Text widget's core can still
    # fire one last scroll update during teardown, invoking a command
    # name that's already gone. It's harmless (a stale scroll-position
    # update to a widget that no longer exists), so we swallow only
    # this specific class of error instead of surfacing Tk's default
    # callback-exception dialog.
    def report_callback_exception(self, exc, val, tb):
        msg = str(val)
        if isinstance(val, tk.TclError) and (
            "invalid command name" in msg or "set 0.0 1.0" in msg
        ):
            return
        traceback.print_exception(exc, val, tb)

    def _install_tcl_bgerror_filter(self):
        """The Application Error dialog isn't a Python exception — it's
        Tcl's own bgerror popup. It fires when Tcl tries to invoke a
        command that no longer exists (a chat bubble's CTkTextbox
        internal scrollbar .set, auto-registered by id() and deleted
        the moment the widget is destroyed mid chat-switch). Because
        the command mapping itself is gone, Tcl never calls back into
        Python at all — report_callback_exception can't see it — so we
        have to override Tcl's bgerror proc directly to filter it."""
        try:
            self.tk.eval(r'''
                proc bgerror {msg} {
                    if {[string match "*invalid command name*" $msg]
                            || [string match "*set 0.0 1.0*" $msg]} {
                        return
                    }
                }
            ''')
        except tk.TclError as e:
            print(f"[BGERROR FILTER] Failed to install: {e}")

    # ═══════════════════════════════════════════════════════
    #  LAYOUT — single responsive grid, no fixed pixel panes
    # ═══════════════════════════════════════════════════════

    def _build(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=0)   # sidebar: intrinsic width
        self.grid_columnconfigure(1, weight=1)   # content: fills remaining space

        # ── Sidebar ───────────────────────────────────────
        self._sidebar = IconSidebar(
            self,
            on_navigate=self._navigate,
            on_mic_toggle=self._cb_mic,
            on_speaker_toggle=self._cb_spk,
            on_hotword_toggle=self._cb_hw,
            on_new_chat=self._new_chat,
            on_open_chat=self._open_chat,
            on_delete_chat=self._delete_chat,
            on_rename_chat=self._rename_chat,
            mic_on=self.mic_on,
            speaker_on=self.speaker_on,
            hotword_on=self.hotword_on)
        self._sidebar.grid(row=0, column=0, sticky="ns")

        # ── Content host (header + panel stack) ────────────
        self._content_host = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self._content_host.grid(row=0, column=1, sticky="nsew")
        self._content_host.grid_rowconfigure(1, weight=1)
        self._content_host.grid_columnconfigure(0, weight=1)

        # ── Header bar (replaces floating .place() badge) ──
        self._header = ctk.CTkFrame(self._content_host, fg_color=BG, height=56,
                                     corner_radius=0)
        self._header.grid(row=0, column=0, sticky="ew", padx=SP_XL, pady=(SP_LG, SP_MD))
        self._header.grid_columnconfigure(0, weight=1)

        self._panel_title = ctk.CTkLabel(
            self._header, text="Chat", font=font(18, "bold"), text_color=TEXT_HI,
            anchor="w")
        self._panel_title.grid(row=0, column=0, sticky="w")

        header_right = ctk.CTkFrame(self._header, fg_color="transparent")
        header_right.grid(row=0, column=1, sticky="e")

        self._dl_btn = ctk.CTkButton(
            header_right, text="⬇", width=32, height=32, font=font(14),
            fg_color=SURFACE_2, hover_color=SURFACE, text_color=TEXT_MED,
            border_width=1, border_color=BORDER, corner_radius=R_LG,
            command=lambda: self.downloads.toggle())
        self._dl_btn.pack(side="left", padx=(0, 8))

        self._mode_badge = ctk.CTkButton(
            header_right, text="○  OFFLINE",
            font=font(11, "bold"), height=32, width=112,
            text_color=TEXT_MED, fg_color=SURFACE_2,
            border_width=1, border_color=BORDER,
            corner_radius=R_LG, hover_color=SURFACE,
            command=self._toggle_mode_click)
        self._mode_badge.pack(side="left")

        # Thin divider under the header for a clean section boundary
        ctk.CTkFrame(self._content_host, fg_color=BORDER, height=1,
                     corner_radius=0).grid(row=0, column=0, sticky="sew",
                                            padx=SP_XL, pady=(0, 0))

        # ── Panel stack ─────────────────────────────────────
        self._panel_stack = ctk.CTkFrame(self._content_host, fg_color=BG, corner_radius=0)
        self._panel_stack.grid(row=1, column=0, sticky="nsew", padx=0, pady=(SP_MD, 0))
        self._panel_stack.grid_rowconfigure(0, weight=1)
        self._panel_stack.grid_columnconfigure(0, weight=1)

        self._build_chat_panel()
        self._build_models_panel()
        self._build_settings_panel()

        self._show_panel("chat")

    def _build_chat_panel(self):
        self._chat_panel = ChatPanel(
            self._panel_stack, self._submit,
            on_new_chat=self._new_chat,
            on_voice_mode=lambda: self._navigate("voice"),
            on_open_models=lambda: self._navigate("models"),
            get_recent_chats=list_chats,
            on_open_chat=self._open_chat,
            on_speak=self._speak_message,
            on_regenerate=self._last_user_message,
            on_voice_input=self._cb_mic,
        )
        self._chat_panel.grid(row=0, column=0, sticky="nsew")

    def _build_models_panel(self):
        self._models_panel = ModelsPanel(self._panel_stack, core_ref=self._get_core())
        self._models_panel.grid(row=0, column=0, sticky="nsew")

    def _build_settings_panel(self):
        self._settings_panel = SettingsPanel(self._panel_stack, core_ref=self._get_core())
        self._settings_panel.grid(row=0, column=0, sticky="nsew")

    def _get_core(self):
        return getattr(self, '_core_ref', None)

    # ═══════════════════════════════════════════════════════
    #  RESPONSIVE BEHAVIOR
    # ═══════════════════════════════════════════════════════

    def _on_resize(self, event):
        if event.widget is not self:
            return
        # Debounce: cancel any pending resize check
        if self._resize_job:
            self.after_cancel(self._resize_job)
        # Schedule a resize check after 400ms of no more Configure events
        self._resize_job = self.after(400, self._check_resize)

    def _check_resize(self):
        """Called after resize events settle to check if compact mode should change."""
        self._resize_job = None
        current_width = self.winfo_width()
        # Only react if width changed significantly (250px threshold prevents input/layout noise)
        if self._last_stable_width is None or abs(current_width - self._last_stable_width) > 250:
            self._last_stable_width = current_width
            compact = current_width < BP_COMPACT
            if compact != self._compact:
                self._compact = compact
                self._sidebar.set_compact(compact)

    # ═══════════════════════════════════════════════════════
    #  PANEL SWITCHING
    # ═══════════════════════════════════════════════════════

    _TITLES = {"chat": "Chat", "models": "Local Models", "settings": "Settings"}

    def _navigate(self, key):
        if key == "voice":
            if not self._voice_mode:
                self._enter_voice_mode()
            self._sidebar._set_active("voice")
            return
        if self._voice_mode:
            self._exit_voice_mode()
        self._show_panel(key)

    def _show_panel(self, key):
        self._current_panel = key
        for p in (self._chat_panel, self._models_panel, self._settings_panel):
            p.grid_remove()
        panels = {"chat": self._chat_panel, "models": self._models_panel,
                  "settings": self._settings_panel}
        if key in panels:
            panels[key].grid(row=0, column=0, sticky="nsew")

        self._panel_title.configure(text=self._TITLES.get(key, ""))
        if key == "chat":
            self._mode_badge.pack(side="left")
        else:
            self._mode_badge.pack_forget()

    # ═══════════════════════════════════════════════════════
    #  CHAT MANAGEMENT (unchanged logic)
    # ═══════════════════════════════════════════════════════

    def _new_chat(self):
        data = create_chat()
        self._current_chat_id = data["id"]
        self._chat_panel.clear_bubbles()
        self._sidebar.refresh_chats(active_id=self._current_chat_id)
        if self._current_panel != "chat":
            self._navigate("chat")
        if self._voice_mode:
            self._exit_voice_mode()

    def _open_chat(self, chat_id):
        data = load_chat(chat_id)
        if not data:
            return
        self._current_chat_id = chat_id
        self._chat_panel.clear_bubbles()
        self._chat_panel.load_messages(data.get("messages", []))
        self._sidebar.refresh_chats(active_id=chat_id)
        if self._current_panel != "chat":
            self._navigate("chat")
        if self._voice_mode:
            self._exit_voice_mode()

    def _rename_chat(self, chat_id, new_title):
        rename_chat(chat_id, new_title)
        self._sidebar.refresh_chats(active_id=self._current_chat_id)
        self._chat_panel.refresh_welcome()

    def _delete_chat(self, chat_id):
        path = _chat_path(chat_id)
        if os.path.exists(path):
            os.remove(path)
        if self._current_chat_id == chat_id:
            chats = list_chats()
            if chats:
                self._open_chat(chats[0]["id"])
            else:
                self._new_chat()
        else:
            self._sidebar.refresh_chats(active_id=self._current_chat_id)

    def _submit(self, text):
        if self._current_panel != "chat":
            return
        self.on_input_callback(text)

    def _speak_message(self, text):
        core = self._get_core()
        if core:
            try: core.add_to_speech(text)
            except Exception: pass

    def _last_user_message(self):
        """Used by the assistant bubble's Regenerate action."""
        if not self._current_chat_id:
            return ""
        data = load_chat(self._current_chat_id)
        if not data:
            return ""
        for msg in reversed(data.get("messages", [])):
            if msg.get("role") == "user":
                return msg.get("content", "")
        return ""

    # ═══════════════════════════════════════════════════════
    #  PUBLIC API (used by main.py) — unchanged signatures
    # ═══════════════════════════════════════════════════════

    def log_msg(self, msg, sender="SYSTEM"):
        role_map = {"USER": "user", "VOICE": "user",
                    "HOROWA AI": "assistant", "SYSTEM": "system"}
        role = role_map.get(sender, "system")
        if role == "system" and sender == "SYSTEM":
            return
        if self._voice_mode:
            if hasattr(self, '_voice_panel'):
                self._voice_panel.log_msg(msg, sender)
            return
        self._chat_panel.add_message(role, msg)
        if self._current_chat_id and role in ("user", "assistant"):
            data = append_message(self._current_chat_id, role, msg)
            if data and data.get("title"):
                self._sidebar.refresh_chats(active_id=self._current_chat_id)

    def _console_write(self, text):
        if self._voice_mode:
            return
        self._chat_panel.console_write(text)

    def _console_write_finish(self):
        if self._voice_mode:
            return
        buf = getattr(self._chat_panel, "get_streaming_text", lambda: "")()
        if self._current_chat_id and buf:
            append_message(self._current_chat_id, "assistant", buf)
        self._chat_panel.console_write_finish()

    def _console_write_finish_deferred(self):
        """Persist/close the streaming bubble only once the letter-by-letter
        typewriter has actually caught up — calling console_write_finish
        early would dump all queued characters onto screen instantly."""
        if self._voice_mode:
            return
        cp = self._chat_panel
        if getattr(cp, "_typewriter_running", False) or getattr(cp, "_pending_chars", None):
            self.after(35, self._console_write_finish_deferred)
            return
        self._console_write_finish()

    def show_thinking(self, thinking):
        self._chat_panel.show_thinking(thinking)
        if self._voice_mode and hasattr(self, '_voice_panel'):
            self._voice_panel.show_thinking(thinking)
        if thinking:
            self._mode_badge.configure(text="◐  PROCESSING", text_color="#F59E0B", border_color="#F59E0B")
        else:
            self.update_status(self._mode)

    def set_sphere_active(self, active, amplitude=0.0):
        if self._voice_mode and hasattr(self, '_voice_panel'):
            self._voice_panel.set_sphere_active(active, amplitude)

    def update_status(self, mode):
        self._mode = mode
        if mode == "ONLINE":
            self._mode_badge.configure(text="●  ONLINE", text_color=GREEN, border_color=GREEN)
        else:
            self._mode_badge.configure(text="○  OFFLINE", text_color=TEXT_MED, border_color=BORDER)

    def notify(self, kind, title, message=None):
        """Central toast entry point — core.py and tools call this
        via main.py callbacks instead of importing ToastManager directly."""
        try:
            self.toasts.show(kind, title, message)
        except Exception:
            pass

    def get_mode(self):
        return self._mode

    def update_hotword_ui(self, on):
        self.hotword_on = on
        self._sidebar.update_hotword_ui(on)

    # ═══════════════════════════════════════════════════════
    #  VOICE MODE
    # ═══════════════════════════════════════════════════════

    def _enter_voice_mode(self):
        self._voice_mode = True
        self._sidebar._voice_mode_active = True
        core = self._get_core()
        if core:
            core.speech.enabled = True
            core.mic_active = self.mic_on
            core.hotword_active = self.hotword_on
            core.start_mic()
        self._sidebar.update_mic_ui(self.mic_on)
        self._sidebar.update_hotword_ui(self.hotword_on)
        self._panel_stack.grid_remove()
        self._mode_badge.grid_remove()
        self._panel_title.configure(text="Voice Mode")
        VoiceModePanel = get_voice_mode()
        self._voice_panel = VoiceModePanel(
            self._content_host,
            on_toggle_mic=self._cb_mic,
            on_toggle_speaker=self._cb_spk,
            on_toggle_hotword=self._cb_hw,
            mic_on=self.mic_on,
            speaker_on=self.speaker_on,
            hotword_on=self.hotword_on)
        self._voice_panel.grid(row=1, column=0, sticky="nsew")

    def _exit_voice_mode(self):
        self._voice_mode = False
        self._sidebar._voice_mode_active = False
        core = self._get_core()
        if core:
            core.mic_active = False
            core.hotword_active = False
            core.speech.enabled = False
        if hasattr(self, '_voice_panel') and self._voice_panel:
            self._voice_panel.grid_remove()
            self._voice_panel.destroy()
            self._voice_panel = None
        self._panel_stack.grid(row=1, column=0, sticky="nsew")
        self._show_panel(self._current_panel)

    # ═══════════════════════════════════════════════════════
    #  CALLBACKS
    # ═══════════════════════════════════════════════════════

    def _cb_mic(self):
        self.mic_on = not self.mic_on
        self._sidebar.update_mic_ui(self.mic_on)
        self.on_toggle_mic()

    def _cb_spk(self):
        self.speaker_on = not self.speaker_on
        self._sidebar.update_speaker_ui(self.speaker_on)
        self.on_toggle_speaker()

    def _cb_hw(self):
        self.hotword_on = not self.hotword_on
        self._sidebar.update_hotword_ui(self.hotword_on)
        self.on_toggle_hotword()

    def _toggle_mode_click(self):
        self.on_toggle_mode()

    def set_sleeping_ui(self, sleeping):
        pass

    def minimize_to_sphere(self):
        self.iconify()

    def restore_from_sphere(self):
        self.deiconify()