"""
Real Time Clock file setup and build launcher.

Prepares a self contained, compile ready copy of the project in Real_Time_Clock_Compile and
drives PlatformIO against that copy, so the sources in the repository are never modified.
The preparation itself and the message block live in rtc_setup_utils.

Run from the project root:  pythonw rtc_setup.pyw
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import ttk

from tkinter import messagebox

from rtc_setup_utils import (ACCENT_RED, AUDIO_VERSIONS, MODULES, PLATFORMS, PROJECT_FILE, REQUIREMENTS_FILE, ROOT,
                             TASK_RUNNER, TEXT_COLOR, UPDATE_FOLDER, WINDOW_BACKGROUND, CompileFolder, StatusArea,
                             ToggleSwitch, console_python, find_platformio, install_requirements,
                             missing_requirements, running_in_venv, venv_python)


CREATE_NEW_CONSOLE = 0x00000010  # Opens the spawned command in its own console window on Windows


def read_environments():
    """
    Read the PlatformIO environment names, so the dropdown never drifts from the ini. The test environments
    (native, and hwtest_* of tests/pio) are not builds of the clock and are left out
    """
    try:
        with open(PROJECT_FILE, "r", encoding="utf8") as current_file:
            names = re.findall(r"^\[env:(.+?)\]", current_file.read(), re.MULTILINE)
    except OSError:
        return []

    return [name for name in names if name != "native" and not name.startswith("hwtest_")]


def spawn_terminal(title, steps):
    """
    Run the steps in one terminal window that stays open until it is dismissed.
    The steps are written to a task file that TASK_RUNNER (rtc_setup_utils.run_terminal_task)
    runs inside the new terminal, so the prompts and retries work the same on every system.
    Returns the Popen of the terminal itself, so the caller can tell when it is closed
    """
    with tempfile.NamedTemporaryFile("w", encoding="utf8", prefix="rtc_task_", suffix=".json",
                                     delete=False) as task_file:
        json.dump({"title": title, "steps": steps}, task_file)

    runner = [console_python(), TASK_RUNNER, "--run-task", task_file.name]

    if os.name == "nt":
        return subprocess.Popen(runner, creationflags=CREATE_NEW_CONSOLE)

    for terminal in (["x-terminal-emulator", "-e"], ["gnome-terminal", "--"], ["xterm", "-e"]):
        if shutil.which(terminal[0]):
            return subprocess.Popen(terminal + runner)

    return subprocess.Popen(runner)  # No terminal emulator available: prompts read no input and count as no


class SetupApp:
    """ The setup window. Collects the build options, then drives CompileFolder and PlatformIO """

    ICON_FILE = os.path.join("data", "neonLogoIcon.ico")
    LAST_ID_FILE = "last_id.txt"

    TEXT_FONT = "Verdana 8 bold"
    BUTTON_WIDTH = 28  # Fits the longest caption
    ENTRY_WIDTH = 26  # Network info inputs (an SSID has up to 32 characters, the field scrolls)
    SSID_MAX_BYTES = 32
    PASSWORD_LENGTHS = range(8, 65)  # WPA2: 8-63 characters, or 64 hexadecimal digits; empty = open network
    MODULE_COLUMNS = 3  # Columns of the module checkbox grid
    PROCESS_POLL_INTERVAL = 500  # How often the spawned terminal is checked, in milliseconds

    def __init__(self):
        self.environments = read_environments()
        self.timezone_value = 2  # Default timezone offset (+2)
        self.clock_id_value = None
        self.action_buttons = []
        self.running_process = None  # Popen of the terminal a build or upload runs in
        self.pio_command = None

        self.root = tk.Tk()
        self.root.resizable(0, 0)
        self.root.title("Real Time Clock setup")
        self.set_colors()

        self.is_production_setup = tk.IntVar()  # 0 = Test Environment ticked
        self.is_auto_monitor = tk.IntVar(value=1)
        self.is_auto_upload = tk.IntVar(value=1)
        self.platform = tk.StringVar(value=PLATFORMS["ESP32"])
        self.module_selections = {label: tk.IntVar(value=0) for label in MODULES}
        self.is_audio_module = tk.IntVar(value=0)
        self.audio_version = tk.StringVar(value="Base")
        self.is_network_info = tk.IntVar(value=0)
        self.network_ssid = tk.StringVar()
        self.network_password = tk.StringVar()

        try:
            self.root.iconbitmap(self.ICON_FILE)
        except tk.TclError:
            pass

        self.set_app_widgets()
        self.center_window()

    def adjust_clock_id(self, delta):
        """ Increment or decrement the clock ID value, clamped to 1-99999 """
        self.clock_id_value = max(1, min(99999, self.clock_id_value + delta))
        self.id_display.config(text=f"{self.clock_id_value:05d}")

    def adjust_timezone(self, delta):
        """ Increment or decrement the timezone value, wrapping at the +/-12 boundary """
        self.timezone_value += delta

        if self.timezone_value > 12:
            self.timezone_value = -12
        elif self.timezone_value < -12:
            self.timezone_value = 12

        display = f"+{self.timezone_value}" if self.timezone_value >= 0 else str(self.timezone_value)
        self.timezone_display.config(text=display)

    def center_window(self):
        """ Size the window to its content and center it on the screen """
        self.root.update_idletasks()
        width = max(self.root.winfo_reqwidth(), 400)
        height = self.root.winfo_reqheight()
        pos_x = (self.root.winfo_screenwidth() - width) // 2
        pos_y = (self.root.winfo_screenheight() - height) // 2

        self.root.wm_minsize(width=width, height=height)
        self.root.geometry(f"{width}x{height}+{pos_x}+{pos_y}")

    def compile_folder(self):
        """ CompileFolder for the processor, modules and options currently selected in the window """
        modules = [MODULES[label] for label in sorted(MODULES) if self.module_selections[label].get() == 1]

        if self.is_audio_module.get() == 1:
            modules.append(AUDIO_VERSIONS[self.audio_version.get()])

        return CompileFolder(platform=self.platform.get(),
                             modules=modules,
                             timezone=self.timezone_value,
                             clock_id=self.clock_id_value if self.is_production_setup.get() == 1 else None,
                             production=self.is_production_setup.get() == 1,
                             network=self.network_info())

    def create_stepper_row(self, parent, text, initial_value, display_width, adjust):
        """
        Build a [caption] [-] [value] [+] row in `parent` and return it together with its value label.
        The clock ID and timezone rows differ only in caption, width and callback
        """
        frame = tk.Frame(parent)
        tk.Label(frame, text=text).pack(side=tk.LEFT, padx=(0, 4))
        tk.Button(frame, text="-", width=2, command=lambda: adjust(-1)).pack(side=tk.LEFT)
        display = tk.Label(frame, text=initial_value, width=display_width,
                           relief=tk.SUNKEN, anchor="center")
        display.pack(side=tk.LEFT, padx=2)
        tk.Button(frame, text="+", width=2, command=lambda: adjust(1)).pack(side=tk.LEFT)

        return frame, display

    def launch_terminal_task(self, title, steps):
        """
        Run PlatformIO steps in one terminal and lock the action buttons until it closes.
        `steps` is a list of dicts: "arguments" (PlatformIO arguments without the Core command
        prefix), optional "prompt" (asked before the step) and optional "retry_prompt" (asked
        after the step fails, until it succeeds or the answer is N). A {"copy": pairs} step is
        passed on as it is (see rtc_setup_utils.run_step)
        """
        if self.pio_command is None:  # Kept once found, looked up again while it is missing
            self.pio_command = find_platformio()

        if self.pio_command is None:
            self.status.show("PlatformIO Core was not found\nInstall it, or add pio to PATH")

            return False

        self.running_process = spawn_terminal(
            title, [step if "copy" in step else
                    {"command": self.pio_command + step["arguments"],
                     "prompt": step.get("prompt"),
                     "retry_prompt": step.get("retry_prompt")} for step in steps])
        self.set_action_buttons_enabled(False)
        self.watch_running_process()

        return True

    def monitor_arguments(self):
        """
        PlatformIO arguments that open the serial monitor. The plain platform environment of the
        repository platformio.ini is enough: board, speed and filters do not depend on the modules
        """
        return ["device", "monitor", "-d", os.path.abspath("."), "-e", self.platform.get()]

    def network_info(self):
        """ (SSID, password) for creds.txt when Include Network Info is ticked and an SSID is entered, else None """
        if self.is_network_info.get() != 1 or not self.network_ssid.get().strip():
            return None

        return self.network_ssid.get(), self.network_password.get()

    def network_info_error(self):
        """ Why the entered network info cannot work on the clock, or an empty string """
        network = self.network_info()

        if network is None:
            return ""

        ssid, password = network

        if any(character in ssid + password for character in "\r\n"):
            return "The SSID and the password cannot contain line breaks"

        if len(ssid.encode("utf8")) > self.SSID_MAX_BYTES:
            return f"The SSID is longer than {self.SSID_MAX_BYTES} bytes"

        if password and len(password.encode("utf8")) not in self.PASSWORD_LENGTHS:
            return "The password has to be empty (open network) or 8 to 64 characters long"

        return ""

    def platform_is_known(self):
        """ Report a missing platform environment in platformio.ini and return False """
        if self.platform.get() in self.environments:
            return True

        self.status.show(f"Environment {self.platform.get()} not found in {PROJECT_FILE}")

        return False

    def prepare_compile_folder(self, folder, prepare_step):
        """
        Refresh the part of the compile folder that one build needs, before that build starts.
        `prepare_step` is the CompileFolder method that copies and edits the files of that build.
        Appends its progress to the status area and returns False when the copy was not made
        """
        if not self.platform_is_known():
            return False

        try:
            for line in prepare_step(folder):
                self.status += line
        except Exception as error:
            self.status.show(f"Failed to prepare the compile folder\n{error}")

            return False

        # The ID is written into Globals.h, so only a firmware build consumes one
        if self.is_production_setup.get() == 1 and prepare_step is CompileFolder.prepare_firmware:
            self.save_and_increment_clock_id()

        return True

    @staticmethod
    def reserve_space(slot, content):
        """
        Fix `slot` to the size of `content` (a widget inside it), so showing and hiding `content`
        with pack() / pack_forget() keeps the space and never resizes the window
        """
        content.pack()
        content.update_idletasks()
        slot.config(width=content.winfo_reqwidth(), height=content.winfo_reqheight())
        slot.pack_propagate(False)
        content.pack_forget()

    def run_arguments(self, environment, *targets):
        """ PlatformIO run arguments against the compile folder, extended with the given targets """
        arguments = ["run", "-d", os.path.abspath(CompileFolder.COMPILE_FOLDER), "-e", environment]

        for target in targets:
            arguments += ["-t", target]

        return arguments

    def run_build_and_upload(self, title, prepare_step, build_targets, upload_targets):
        """
        Refresh the files this build needs, then build and upload in the same terminal.
        With Auto-Upload ticked the upload starts right after a successful build, otherwise it is
        offered with a prompt. A failed upload offers a retry until the answer is N; a failed build
        ends the task without a retry. With Auto-Monitor ticked the serial monitor follows a
        successful upload in that same terminal. A production build (Test Environment unticked)
        copies its image to UPDATE_FOLDER after a successful build, before the upload
        """
        self.status.clear()
        is_filesystem = prepare_step is CompileFolder.prepare_filesystem
        network_error = self.network_info_error() if is_filesystem else ""

        if network_error:
            self.status.show(network_error)

            return

        folder = self.compile_folder()
        environment = folder.environment

        if not self.prepare_compile_folder(folder, prepare_step):
            return

        steps = [{"arguments": self.run_arguments(environment, *build_targets)}]

        if folder.production:
            image, copy_name = self.update_copy_names(folder, prepare_step)
            steps.append({"copy": [[os.path.abspath(folder.compiled(".pio", "build", environment, image)),
                                    os.path.abspath(os.path.join(UPDATE_FOLDER, copy_name))]]})
            self.status += f"{image} will be copied to {UPDATE_FOLDER}/{copy_name}"

        steps += [{"arguments": self.run_arguments(environment, *upload_targets),
                  "prompt": None if self.is_auto_upload.get() == 1 else "Upload now?",
                  "retry_prompt": "Upload failed. Retry?"}]

        if self.is_auto_monitor.get() == 1:
            steps.append({"arguments": self.monitor_arguments()})

        if not self.launch_terminal_task(title, steps):
            return

        self.status += f"{title} started for {environment}"
        self.status.show()

    def run_monitor(self):
        """
        Open a serial monitor terminal for the selected environment.
        Reads the repository platformio.ini, so the compile folder does not have to be prepared
        """
        self.status.clear()
        environment = self.platform.get()

        if not self.platform_is_known():
            return

        if not self.launch_terminal_task("Serial Monitor", [{"arguments": self.monitor_arguments()}]):
            return

        self.status += f"Serial Monitor Started for {environment}"
        self.status.show()

    def save_and_increment_clock_id(self):
        """ Write the incremented ID to last_id.txt and update the UI display """
        self.clock_id_value += 1

        with open(self.LAST_ID_FILE, "w", encoding="utf8") as current_file:
            current_file.write(str(self.clock_id_value))

        self.id_display.config(text=f"{self.clock_id_value:05d}")

    def set_action_buttons_enabled(self, is_enabled):
        """ Grey out the build, upload and monitor buttons while a terminal is open """
        for button in self.action_buttons:
            button.config(state=tk.NORMAL if is_enabled else tk.DISABLED)

    def set_app_widgets(self):
        """ Create widgets in the application """
        cb = ttk.Checkbutton(self.root, text="Test Environment",
                             variable=self.is_production_setup, onvalue=0, offvalue=1,
                             command=self.toggle_test_environment)
        # The clock ID row and the audio version switch keep their space while hidden (see reserve_space)
        id_slot = tk.Frame(self.root)
        self.id_frame, self.id_display = self.create_stepper_row(
            id_slot, "Clock ID:", "-----", 6, self.adjust_clock_id)
        timezone_frame, self.timezone_display = self.create_stepper_row(
            self.root, "Timezone Offset:", "+2", 4, self.adjust_timezone)

        processor_label = tk.Label(self.root, text="Processor")
        self.platform_switch = ToggleSwitch(self.root, self.platform, *PLATFORMS.items())

        modules_label = tk.Label(self.root, text="Modules")
        modules_frame = tk.Frame(self.root)

        for index, label in enumerate(sorted(MODULES)):  # Alphabetical, row by row
            ttk.Checkbutton(modules_frame, text=label, variable=self.module_selections[label]).grid(
                row=index // self.MODULE_COLUMNS, column=index % self.MODULE_COLUMNS, sticky="w", padx=4)

        self.cb_audio = ttk.Checkbutton(self.root, text="Audio Module", variable=self.is_audio_module,
                                        command=self.toggle_audio_module)
        audio_slot = tk.Frame(self.root)
        self.audio_switch = ToggleSwitch(audio_slot, self.audio_version,
                                         *[(label, label) for label in AUDIO_VERSIONS])
        self.audio_switch.set_enabled(False)  # Only the base version exists for now

        cb_network = ttk.Checkbutton(self.root, text="Include Network Info", variable=self.is_network_info,
                                     command=self.toggle_network_info)
        network_slot = tk.Frame(self.root)
        self.network_frame = tk.Frame(network_slot)

        for row, (text, variable) in enumerate((("SSID:", self.network_ssid), ("PASS:", self.network_password))):
            tk.Label(self.network_frame, text=text).grid(row=row, column=0, sticky="e", padx=(0, 4), pady=1)
            tk.Entry(self.network_frame, textvariable=variable, width=self.ENTRY_WIDTH, relief=tk.SUNKEN,
                     insertbackground=TEXT_COLOR).grid(row=row, column=1, pady=1)

        # Each build refreshes only the files it owns, then offers its own upload in the
        # same terminal. Buttons are greyed out while that terminal is open
        build_buttons = []

        for text, title, prepare, build_targets, upload_targets in (
                ("Build and Upload Firmware", "Firmware build and upload",
                 CompileFolder.prepare_firmware, (), ("upload",)),
                ("Build and Upload File System", "File system build and upload",
                 CompileFolder.prepare_filesystem, ("buildfs",), ("uploadfs",))):
            build_buttons.append(tk.Button(
                self.root, text=text, width=self.BUTTON_WIDTH,
                command=lambda t=title, p=prepare, b=build_targets, u=upload_targets:
                    self.run_build_and_upload(t, p, b, u)))

        auto_upload_cb = ttk.Checkbutton(self.root, text="Auto-Upload",
                                         variable=self.is_auto_upload)
        auto_monitor_cb = ttk.Checkbutton(self.root, text="Auto-Monitor",
                                          variable=self.is_auto_monitor)
        monitor_button = tk.Button(self.root, text="Serial Monitor", width=self.BUTTON_WIDTH,
                                   command=self.run_monitor)
        self.action_buttons += build_buttons + [monitor_button]
        self.status = StatusArea(self.root)

        for element in [cb, id_slot, timezone_frame, processor_label,
                        self.platform_switch, modules_label, modules_frame, self.cb_audio, audio_slot,
                        auto_upload_cb, build_buttons[0], cb_network, network_slot, build_buttons[1],
                        auto_monitor_cb, monitor_button, self.status]:
            element.pack(pady=3)

        self.reserve_space(id_slot, self.id_frame)
        self.reserve_space(audio_slot, self.audio_switch)
        self.reserve_space(network_slot, self.network_frame)

    def set_colors(self):
        """
        Dark window with white text. Tk widgets take the colours from the option database; the
        checkboxes are ttk widgets in the "clam" theme, which draws a red X on a white box
        """
        self.root.configure(background=WINDOW_BACKGROUND)

        for option, value in (("*Font", self.TEXT_FONT), ("*Background", WINDOW_BACKGROUND),
                              ("*Foreground", TEXT_COLOR), ("*activeBackground", "#555"),
                              ("*activeForeground", TEXT_COLOR), ("*highlightBackground", WINDOW_BACKGROUND)):
            self.root.option_add(option, value)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TCheckbutton", font=self.TEXT_FONT, background=WINDOW_BACKGROUND,
                        foreground=TEXT_COLOR, indicatorbackground="white",
                        indicatorforeground=ACCENT_RED, focuscolor=WINDOW_BACKGROUND)
        style.map("TCheckbutton", background=[("active", WINDOW_BACKGROUND)],
                  indicatorbackground=[("pressed", "white"), ("active", "white")])

    def toggle_audio_module(self):
        """
        The audio module runs on the ESP32 only: while it is ticked the processor switch is set to the
        ESP32 and disabled, and the Base / Extended switch is shown under the checkbox
        """
        if self.is_audio_module.get() == 1:
            self.platform.set(PLATFORMS["ESP32"])
            self.platform_switch.set_enabled(False)
            self.audio_switch.pack()
        else:
            self.platform_switch.set_enabled(True)
            self.audio_switch.pack_forget()

    def toggle_network_info(self):
        """ Show the SSID and password inputs while Include Network Info is ticked """
        if self.is_network_info.get() == 1:
            self.network_frame.pack()
        else:
            self.network_frame.pack_forget()

    def toggle_test_environment(self):
        """
        A production build (Test Environment unticked) always uses a clock ID: show the clock ID row
        with the ID from LAST_ID_FILE. When the file cannot be read, Test Environment is ticked
        again. Ticking Test Environment hides the row and builds without an ID
        """
        if self.is_production_setup.get() != 1:
            self.id_frame.pack_forget()

            return

        try:
            with open(self.LAST_ID_FILE, "r", encoding="utf8") as current_file:
                self.clock_id_value = int(current_file.read().strip())
                self.id_display.config(text=f"{self.clock_id_value:05d}")
        except (OSError, ValueError) as error:
            error_detail = ("Create it in the project root" if isinstance(error, OSError)
                            else "Verify the file is not empty")
            self.is_production_setup.set(0)  # Back to Test Environment: no production build without an ID
            self.status.show(f"Could not read \"{self.LAST_ID_FILE}\"\n{error_detail}")

            return

        self.id_frame.pack()

    @staticmethod
    def update_copy_names(folder, prepare_step):
        """
        Image a production build copies to UPDATE_FOLDER, and its name there: firmware.bin becomes
        <clock ID>.bin and littlefs.bin becomes FS.bin, or FS_with_creds.bin when it carries creds.txt
        """
        if prepare_step is CompileFolder.prepare_firmware:
            return "firmware.bin", f"{folder.clock_id:05d}.bin" if folder.clock_id is not None else "firmware.bin"

        return "littlefs.bin", "FS_with_creds.bin" if folder.network is not None else "FS.bin"

    def watch_running_process(self):
        """ Re-enable the buttons once the spawned terminal is gone """
        if self.running_process is not None and self.running_process.poll() is None:
            self.root.after(self.PROCESS_POLL_INTERVAL, self.watch_running_process)

            return

        self.running_process = None
        self.set_action_buttons_enabled(True)

    def start(self):
        self.root.mainloop()


def start_in_venv():
    """
    Make sure the launcher runs from the .venv with every package of REQUIREMENTS_FILE installed. Asks before
    creating the .venv or installing into it. Returns True when this process should go on; False after the
    launcher was started again from the .venv
    """
    missing = missing_requirements([REQUIREMENTS_FILE])

    if missing:
        prompt = tk.Tk()
        prompt.withdraw()
        allowed = messagebox.askyesno("rtc_setup", "Install these Python packages into .venv (not system-wide)?\n\n"
                                      + "\n".join(missing) + "\n\nWithout them file system builds fail.", parent=prompt)

        if allowed:
            try:
                install_requirements([REQUIREMENTS_FILE])
            except RuntimeError as error:
                messagebox.showerror("rtc_setup", str(error), parent=prompt)
                allowed = False

        prompt.destroy()

        if not allowed and not running_in_venv():
            return True

    if running_in_venv() or not os.path.isfile(venv_python(gui=True)):
        return True

    subprocess.Popen([venv_python(gui=True), os.path.join(ROOT, "rtc_setup.pyw"), *sys.argv[1:]], cwd=ROOT)

    return False


if __name__ == "__main__":
    os.chdir(ROOT)

    if start_in_venv():
        SetupApp().start()
