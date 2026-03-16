import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText
import subprocess
import threading
import os
import time
from datetime import datetime

# 지원하는 영상 파일 확장자 목록
VIDEO_EXTENSIONS = {
    ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".vob", ".dat",
    ".webm", ".m4v", ".mpg", ".mpeg", ".3gp", ".ts", ".mts", ".m2ts"
}

# 지원하는 오디오 파일 확장자 목록
AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"
}

# mlx-whisper용 HuggingFace 모델 ID 매핑
WHISPER_MODELS = {
    "tiny": "mlx-community/whisper-tiny-mlx",
    "base": "mlx-community/whisper-base-mlx",
    "small": "mlx-community/whisper-small-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "large-v3": "mlx-community/whisper-large-v3-mlx",
}

class MediaExtractorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("미디어 추출기 + 자막 생성기")
        self.root.geometry("700x850")
        self.root.configure(padx=20, pady=10)
        
        # ======= 탭 노트북 (기능별 구역 분리) =======
        notebook = ttk.Notebook(root)
        notebook.pack(fill="x")
        
        # --- 탭 1: 단일 파일 모드 ---
        tab_single = tk.Frame(notebook, padx=15, pady=10)
        notebook.add(tab_single, text="  단일 파일  ")
        self._build_single_tab(tab_single)
        
        # --- 탭 2: 일괄 배치 모드 ---
        tab_batch = tk.Frame(notebook, padx=15, pady=10)
        notebook.add(tab_batch, text="  일괄 배치  ")
        self._build_batch_tab(tab_batch)
        
        # --- 탭 3: 자막 생성 모드 ---
        tab_stt = tk.Frame(notebook, padx=15, pady=10)
        notebook.add(tab_stt, text="  자막 생성 (STT)  ")
        self._build_stt_tab(tab_stt)
        
        # --- 탭 4: SRT → TXT 변환 모드 ---
        tab_srt2txt = tk.Frame(notebook, padx=15, pady=10)
        notebook.add(tab_srt2txt, text="  SRT → TXT  ")
        self._build_srt2txt_tab(tab_srt2txt)
        
        # --- 탭 5: YouTube 자막 추출 모드 ---
        tab_yt = tk.Frame(notebook, padx=15, pady=10)
        notebook.add(tab_yt, text="  YouTube 자막  ")
        self._build_youtube_tab(tab_yt)
        
        # ======= 진행 상태 바 =======
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(root, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(fill="x", pady=(8, 0))
        
        self.status_var = tk.StringVar(value="대기 중...")
        tk.Label(root, textvariable=self.status_var, fg="#333", font=("Arial", 10)).pack(pady=2)
        
        # ======= 작업 히스토리 로그 영역 =======
        log_label_frame = tk.Frame(root)
        log_label_frame.pack(fill="x", pady=(5, 0))
        tk.Label(log_label_frame, text="📋 작업 히스토리", font=("Arial", 11, "bold")).pack(side="left")
        tk.Button(log_label_frame, text="로그 지우기", font=("Arial", 9),
                  command=self.clear_log).pack(side="right")
        
        self.log_text = ScrolledText(root, height=12, font=("Courier", 10),
                                      bg="#1e1e1e", fg="#d4d4d4",
                                      insertbackground="white", wrap="word")
        self.log_text.pack(fill="both", expand=True, pady=(3, 0))
        self.log_text.config(state="disabled")
        
        # 로그 텍스트 색상 태그 정의
        self.log_text.tag_config("time", foreground="#569CD6")
        self.log_text.tag_config("success", foreground="#6A9955")
        self.log_text.tag_config("error", foreground="#F44747")
        self.log_text.tag_config("info", foreground="#DCDCAA")
        self.log_text.tag_config("header", foreground="#C586C0", font=("Courier", 10, "bold"))
        
        # 시작 로그 기록
        self.log("앱 시작됨", tag="info")
        
    # ===============================================
    # 로그 기록 함수
    # ===============================================
    def log(self, message, tag="info"):
        """히스토리 로그에 타임스탬프와 함께 메시지를 기록합니다."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.config(state="normal")
        self.log_text.insert("end", f"[{timestamp}] ", "time")
        self.log_text.insert("end", f"{message}\n", tag)
        self.log_text.see("end")  # 자동 스크롤
        self.log_text.config(state="disabled")
    
    def clear_log(self):
        """로그 영역을 비웁니다."""
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")
        self.log("로그 초기화됨", tag="info")
    
    @staticmethod
    def _elapsed_str(seconds):
        """경과 시간을 사람이 읽기 쉬운 형태로 변환합니다."""
        if seconds < 60:
            return f"{seconds:.1f}초"
        m = int(seconds // 60)
        s = seconds % 60
        return f"{m}분 {s:.1f}초"
        
    # ===============================================
    # 탭 1: 단일 파일 모드 UI 구성
    # ===============================================
    def _build_single_tab(self, parent):
        self.input_file_path = tk.StringVar()
        self.output_dir_path = tk.StringVar()
        
        tk.Label(parent, text="입력 파일:", font=("Arial", 11, "bold")).pack(anchor="w")
        f1 = tk.Frame(parent); f1.pack(fill="x", pady=3)
        tk.Entry(f1, textvariable=self.input_file_path).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f1, text="파일 선택", command=self.browse_input).pack(side="right")
        
        tk.Label(parent, text="저장 폴더:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(8, 0))
        f2 = tk.Frame(parent); f2.pack(fill="x", pady=3)
        tk.Entry(f2, textvariable=self.output_dir_path).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f2, text="폴더 선택", command=self.browse_output).pack(side="right")
        
        bf = tk.Frame(parent); bf.pack(pady=15)
        tk.Button(bf, text="MP4 변환", width=14, height=2, command=self.extract_mp4).grid(row=0, column=0, padx=4)
        tk.Button(bf, text="MP3 추출", width=14, height=2, command=self.extract_mp3).grid(row=0, column=1, padx=4)
        tk.Button(bf, text="자막 추출(SRT)", width=14, height=2, command=self.extract_srt).grid(row=0, column=2, padx=4)
    
    # ===============================================
    # 탭 2: 일괄 배치 모드 UI 구성
    # ===============================================
    def _build_batch_tab(self, parent):
        self.batch_input_dir = tk.StringVar()
        self.batch_output_dir = tk.StringVar()
        
        tk.Label(parent, text="영상 폴더:", font=("Arial", 11, "bold")).pack(anchor="w")
        f1 = tk.Frame(parent); f1.pack(fill="x", pady=3)
        tk.Entry(f1, textvariable=self.batch_input_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f1, text="폴더 선택", command=self.browse_batch_input).pack(side="right")
        
        tk.Label(parent, text="저장 폴더:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(8, 0))
        f2 = tk.Frame(parent); f2.pack(fill="x", pady=3)
        tk.Entry(f2, textvariable=self.batch_output_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f2, text="폴더 선택", command=self.browse_batch_output).pack(side="right")
        
        bf = tk.Frame(parent); bf.pack(pady=15)
        tk.Button(bf, text="전체→MP4", width=14, height=2, bg="#4A90D9", fg="white",
                  command=lambda: self.batch_convert("mp4")).grid(row=0, column=0, padx=4)
        tk.Button(bf, text="전체→MP3", width=14, height=2, bg="#D9534F", fg="white",
                  command=lambda: self.batch_convert("mp3")).grid(row=0, column=1, padx=4)
        tk.Button(bf, text="전체→MP4+MP3", width=14, height=2, bg="#5CB85C", fg="white",
                  command=lambda: self.batch_convert("both")).grid(row=0, column=2, padx=4)
    
    # ===============================================
    # 탭 3: 자막 생성(STT) 모드 UI 구성
    # ===============================================
    def _build_stt_tab(self, parent):
        self.stt_input_path = tk.StringVar()
        self.stt_output_dir = tk.StringVar()
        self.stt_model_var = tk.StringVar(value="base")
        self.stt_lang_var = tk.StringVar(value="ko")
        
        tk.Label(parent, text="입력 (영상/오디오 파일 또는 폴더):", font=("Arial", 11, "bold")).pack(anchor="w")
        f1 = tk.Frame(parent); f1.pack(fill="x", pady=3)
        tk.Entry(f1, textvariable=self.stt_input_path).pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Button(f1, text="파일", command=self.stt_browse_file).pack(side="left", padx=2)
        tk.Button(f1, text="폴더", command=self.stt_browse_dir).pack(side="right")
        
        tk.Label(parent, text="자막 저장 폴더:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(8, 0))
        f2 = tk.Frame(parent); f2.pack(fill="x", pady=3)
        tk.Entry(f2, textvariable=self.stt_output_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f2, text="폴더 선택", command=self.stt_browse_output).pack(side="right")
        
        opt_frame = tk.LabelFrame(parent, text="옵션", padx=10, pady=8)
        opt_frame.pack(fill="x", pady=10)
        
        tk.Label(opt_frame, text="Whisper 모델:").grid(row=0, column=0, sticky="w", padx=5)
        ttk.Combobox(opt_frame, textvariable=self.stt_model_var,
                     values=list(WHISPER_MODELS.keys()), width=12, state="readonly").grid(row=0, column=1, padx=5, pady=3)
        
        tk.Label(opt_frame, text="언어:").grid(row=0, column=2, sticky="w", padx=(20, 5))
        ttk.Combobox(opt_frame, textvariable=self.stt_lang_var,
                     values=["ko", "en", "ja", "zh", "auto"], width=8, state="readonly").grid(row=0, column=3, padx=5, pady=3)
        
        info_text = (
            "• tiny→base→small→medium→large-v3 순으로 정확도 ↑ 속도 ↓\n"
            "• 엔진: MLX (Apple Silicon GPU 가속) / 언어 'auto': 자동 감지"
        )
        tk.Label(opt_frame, text=info_text, justify="left", fg="#666", font=("Arial", 9)).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(5, 0))
        
        bf = tk.Frame(parent); bf.pack(pady=10)
        tk.Button(bf, text="🎙 자막 생성 시작", width=20, height=2, bg="#8E44AD", fg="white",
                  font=("Arial", 11, "bold"), command=self.generate_subtitles).pack()
        
    # ===============================================
    # 탭 4: SRT → TXT 변환 UI 구성
    # ===============================================
    def _build_srt2txt_tab(self, parent):
        self.srt2txt_input_path = tk.StringVar()
        self.srt2txt_output_dir = tk.StringVar()
        
        tk.Label(parent, text="입력 (SRT 파일 또는 폴더):", font=("Arial", 11, "bold")).pack(anchor="w")
        f1 = tk.Frame(parent); f1.pack(fill="x", pady=3)
        tk.Entry(f1, textvariable=self.srt2txt_input_path).pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Button(f1, text="파일", command=self.srt2txt_browse_file).pack(side="left", padx=2)
        tk.Button(f1, text="폴더", command=self.srt2txt_browse_dir).pack(side="right")
        
        tk.Label(parent, text="TXT 저장 폴더:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(8, 0))
        f2 = tk.Frame(parent); f2.pack(fill="x", pady=3)
        tk.Entry(f2, textvariable=self.srt2txt_output_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f2, text="폴더 선택", command=self.srt2txt_browse_output).pack(side="right")
        
        info_text = (
            "• SRT 파일에서 번호·타임스탬프를 제거하고 텍스트만 추출합니다\n"
            "• 폴더 선택 시 폴더 내 모든 .srt 파일을 일괄 변환합니다"
        )
        tk.Label(parent, text=info_text, justify="left", fg="#666", font=("Arial", 9)).pack(anchor="w", pady=(8, 0))
        
        bf = tk.Frame(parent); bf.pack(pady=15)
        tk.Button(bf, text="📝 TXT 변환 시작", width=20, height=2, bg="#2E86C1", fg="white",
                  font=("Arial", 11, "bold"), command=self.convert_srt_to_txt).pack()
    
    def srt2txt_browse_file(self):
        f = filedialog.askopenfilename(title="SRT 파일 선택",
                                       filetypes=[("SRT 자막", "*.srt"), ("모든 파일", "*.*")])
        if f:
            self.srt2txt_input_path.set(f)
            if not self.srt2txt_output_dir.get():
                self.srt2txt_output_dir.set(os.path.dirname(f))
    
    def srt2txt_browse_dir(self):
        d = filedialog.askdirectory(title="SRT 폴더 선택")
        if d:
            self.srt2txt_input_path.set(d)
            if not self.srt2txt_output_dir.get():
                self.srt2txt_output_dir.set(d)
    
    def srt2txt_browse_output(self):
        d = filedialog.askdirectory(title="TXT 저장 폴더 선택")
        if d: self.srt2txt_output_dir.set(d)
    
    # ===============================================
    # SRT → TXT 변환 로직
    # ===============================================
    @staticmethod
    def _parse_srt_to_text(srt_path):
        """SRT 파일에서 순수 텍스트만 추출합니다."""
        import re
        lines = []
        with open(srt_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                # 빈 줄, 시퀀스 번호, 타임스탬프 라인 건너뛰기
                if not line:
                    continue
                if re.match(r'^\d+$', line):
                    continue
                if re.match(r'\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}[,.]\d{3}', line):
                    continue
                lines.append(line)
        return "\n".join(lines)
    
    def convert_srt_to_txt(self):
        input_path = self.srt2txt_input_path.get()
        out_dir = self.srt2txt_output_dir.get()
        
        if not input_path or not out_dir:
            messagebox.showwarning("필수 확인", "입력 경로와 저장 폴더를 선택해주세요.")
            return
        
        # 대상 파일 목록 수집
        if os.path.isfile(input_path):
            target_files = [input_path]
        elif os.path.isdir(input_path):
            target_files = [
                os.path.join(input_path, f) for f in sorted(os.listdir(input_path))
                if os.path.isfile(os.path.join(input_path, f))
                and f.lower().endswith(".srt")
            ]
        else:
            messagebox.showerror("오류", "유효하지 않은 경로입니다.")
            return
        
        if not target_files:
            messagebox.showwarning("파일 없음", "처리할 SRT 파일이 없습니다.")
            return
        
        self.set_all_buttons_state("disabled")
        self.progress_bar.config(mode="determinate")
        self.progress_var.set(0)
        
        self.log(f"━━━ SRT → TXT 변환 시작 ({len(target_files)}개 파일) ━━━", tag="header")
        
        def convert_task():
            total = len(target_files)
            ok_count = 0
            batch_t0 = time.time()
            
            for idx, fpath in enumerate(target_files, 1):
                fname = os.path.basename(fpath)
                base = os.path.splitext(fname)[0]
                self.status_var.set(f"[{idx}/{total}] {fname} 변환 중...")
                
                try:
                    text = self._parse_srt_to_text(fpath)
                    txt_path = os.path.join(out_dir, f"{base}.txt")
                    with open(txt_path, "w", encoding="utf-8") as f:
                        f.write(text)
                    ok_count += 1
                    self.log(f"  [{idx}/{total}] ✅ {fname} → {base}.txt", tag="success")
                except Exception as e:
                    self.log(f"  [{idx}/{total}] ❌ {fname} 실패: {str(e)[:80]}", tag="error")
                
                self.progress_var.set(idx / total * 100)
            
            batch_elapsed = time.time() - batch_t0
            self.status_var.set("변환 완료!")
            self.log(f"━━━ SRT→TXT 완료: {ok_count}/{total} 성공 | 소요: {self._elapsed_str(batch_elapsed)} ━━━", tag="header")
            messagebox.showinfo("결과", f"성공: {ok_count}/{total}\n소요: {self._elapsed_str(batch_elapsed)}")
            self.set_all_buttons_state("normal")
        
        threading.Thread(target=convert_task, daemon=True).start()
    
    # ===============================================
    # 파일/폴더 탐색 함수
    # ===============================================
    def browse_input(self):
        f = filedialog.askopenfilename(title="입력 파일 선택")
        if f:
            self.input_file_path.set(f)
            if not self.output_dir_path.get():
                self.output_dir_path.set(os.path.dirname(f))
    
    def browse_output(self):
        d = filedialog.askdirectory(title="저장 폴더 선택")
        if d: self.output_dir_path.set(d)
    
    def browse_batch_input(self):
        d = filedialog.askdirectory(title="영상 폴더 선택")
        if d:
            self.batch_input_dir.set(d)
            if not self.batch_output_dir.get():
                self.batch_output_dir.set(d)
    
    def browse_batch_output(self):
        d = filedialog.askdirectory(title="저장 폴더 선택")
        if d: self.batch_output_dir.set(d)
    
    def stt_browse_file(self):
        f = filedialog.askopenfilename(title="영상/오디오 파일 선택")
        if f:
            self.stt_input_path.set(f)
            if not self.stt_output_dir.get():
                self.stt_output_dir.set(os.path.dirname(f))
    
    def stt_browse_dir(self):
        d = filedialog.askdirectory(title="영상/오디오 폴더 선택")
        if d:
            self.stt_input_path.set(d)
            if not self.stt_output_dir.get():
                self.stt_output_dir.set(d)
    
    def stt_browse_output(self):
        d = filedialog.askdirectory(title="자막 저장 폴더 선택")
        if d: self.stt_output_dir.set(d)
    
    # ===============================================
    # 공용 유틸리티
    # ===============================================
    def set_all_buttons_state(self, state):
        def recurse(widget):
            for child in widget.winfo_children():
                if isinstance(child, tk.Button):
                    child.config(state=state)
                recurse(child)
        recurse(self.root)
    
    def check_paths(self):
        inp = self.input_file_path.get()
        out = self.output_dir_path.get()
        if not inp or not out:
            messagebox.showwarning("필수 확인", "파일과 저장 폴더를 선택해주세요.")
            return False, None, None
        return True, inp, out
    
    def check_batch_paths(self):
        i = self.batch_input_dir.get()
        o = self.batch_output_dir.get()
        if not i or not o:
            messagebox.showwarning("필수 확인", "영상 폴더와 저장 폴더를 선택해주세요.")
            return False, None, None
        return True, i, o
    
    # ===============================================
    # 단일 파일 ffmpeg 실행 (로그 포함)
    # ===============================================
    def run_ffmpeg(self, cmd, task_type, input_file):
        """ffmpeg 명령 실행 + 히스토리 로그 기록"""
        fname = os.path.basename(input_file)
        self.status_var.set("변환 중...")
        self.progress_bar.config(mode="indeterminate")
        self.progress_bar.start(10)
        self.set_all_buttons_state("disabled")
        
        self.log(f"━━━ {task_type} 시작 ━━━", tag="header")
        self.log(f"  파일: {fname}", tag="info")
        self.log(f"  옵션: ffmpeg {' '.join(cmd[1:])}", tag="info")

        def task():
            t0 = time.time()
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                _, stderr = proc.communicate()
                elapsed = time.time() - t0
                
                if proc.returncode == 0:
                    self.status_var.set("완료!")
                    self.log(f"  ✅ 성공 | 소요 시간: {self._elapsed_str(elapsed)}", tag="success")
                else:
                    self.status_var.set("오류")
                    self.log(f"  ❌ 실패 | 소요 시간: {self._elapsed_str(elapsed)}", tag="error")
                    self.log(f"  오류: {stderr[-200:]}", tag="error")
            except FileNotFoundError:
                self.log("  ❌ ffmpeg이 설치되어 있지 않습니다", tag="error")
            except Exception as e:
                self.log(f"  ❌ 오류: {str(e)}", tag="error")
            finally:
                self.progress_bar.stop()
                self.progress_bar.config(mode="determinate")
                self.progress_var.set(0)
                self.set_all_buttons_state("normal")
        threading.Thread(target=task, daemon=True).start()

    # ===============================================
    # 단일 파일 추출
    # ===============================================
    def extract_mp4(self):
        ok, inp, out = self.check_paths()
        if not ok: return
        b = os.path.splitext(os.path.basename(inp))[0]
        o = os.path.join(out, f"{b}.mp4")
        cmd = ["ffmpeg", "-y", "-i", inp, "-c:v", "libx264", "-preset", "fast", "-c:a", "aac", o]
        self.run_ffmpeg(cmd, "MP4 변환", inp)

    def extract_mp3(self):
        ok, inp, out = self.check_paths()
        if not ok: return
        b = os.path.splitext(os.path.basename(inp))[0]
        o = os.path.join(out, f"{b}.mp3")
        cmd = ["ffmpeg", "-y", "-i", inp, "-q:a", "0", "-map", "a", o]
        self.run_ffmpeg(cmd, "MP3 추출", inp)

    def extract_srt(self):
        ok, inp, out = self.check_paths()
        if not ok: return
        b = os.path.splitext(os.path.basename(inp))[0]
        o = os.path.join(out, f"{b}_subtitle.srt")
        cmd = ["ffmpeg", "-y", "-i", inp, "-map", "0:s", o]
        self.run_ffmpeg(cmd, "자막 추출(내장)", inp)

    # ===============================================
    # 일괄 배치 변환 (로그 포함)
    # ===============================================
    def batch_convert(self, mode):
        ok, in_dir, out_dir = self.check_batch_paths()
        if not ok: return
        
        files = [f for f in sorted(os.listdir(in_dir))
                 if os.path.isfile(os.path.join(in_dir, f))
                 and os.path.splitext(f)[1].lower() in VIDEO_EXTENSIONS]
        if not files:
            messagebox.showwarning("파일 없음", "영상 파일이 없습니다.")
            return
        
        label = {"mp4": "MP4", "mp3": "MP3", "both": "MP4+MP3"}[mode]
        if not messagebox.askyesno("확인", f"{len(files)}개 파일을 [{label}]로 변환합니까?"):
            return
        
        self.set_all_buttons_state("disabled")
        self.progress_bar.config(mode="determinate")
        self.progress_var.set(0)
        
        self.log(f"━━━ 일괄 배치 [{label}] 시작 ({len(files)}개 파일) ━━━", tag="header")
        self.log(f"  입력 폴더: {in_dir}", tag="info")
        self.log(f"  저장 폴더: {out_dir}", tag="info")
        
        def batch_task():
            total = len(files)
            ok_count = 0
            fails = []
            batch_t0 = time.time()
            
            for i, fname in enumerate(files, 1):
                inp = os.path.join(in_dir, fname)
                base = os.path.splitext(fname)[0]
                self.status_var.set(f"[{i}/{total}] {fname}")
                file_t0 = time.time()
                
                success = True
                if mode in ("mp4", "both"):
                    r = subprocess.run(["ffmpeg", "-y", "-i", inp, "-c:v", "libx264", "-preset", "fast", "-c:a", "aac",
                                        os.path.join(out_dir, f"{base}.mp4")], capture_output=True)
                    if r.returncode != 0:
                        fails.append(fname)
                        self.log(f"  [{i}/{total}] ❌ {fname} (MP4 실패)", tag="error")
                        success = False
                
                if success and mode in ("mp3", "both"):
                    r = subprocess.run(["ffmpeg", "-y", "-i", inp, "-q:a", "0", "-map", "a",
                                        os.path.join(out_dir, f"{base}.mp3")], capture_output=True)
                    if r.returncode != 0:
                        fails.append(fname)
                        self.log(f"  [{i}/{total}] ❌ {fname} (MP3 실패)", tag="error")
                        success = False
                
                file_elapsed = time.time() - file_t0
                if success:
                    ok_count += 1
                    self.log(f"  [{i}/{total}] ✅ {fname} → {self._elapsed_str(file_elapsed)}", tag="success")
                
                self.progress_var.set(i / total * 100)
            
            batch_elapsed = time.time() - batch_t0
            self.status_var.set("배치 완료!")
            self.log(f"━━━ 배치 완료: {ok_count}/{total} 성공 | 총 소요: {self._elapsed_str(batch_elapsed)} ━━━", tag="header")
            messagebox.showinfo("결과", f"성공: {ok_count} / {total}\n총 소요: {self._elapsed_str(batch_elapsed)}")
            self.set_all_buttons_state("normal")
        
        threading.Thread(target=batch_task, daemon=True).start()
    
    # ===============================================
    # 자막 생성 (MLX Whisper STT) - 로그 포함
    # ===============================================
    def generate_subtitles(self):
        input_path = self.stt_input_path.get()
        out_dir = self.stt_output_dir.get()
        
        if not input_path or not out_dir:
            messagebox.showwarning("필수 확인", "입력 경로와 저장 폴더를 선택해주세요.")
            return
        
        if os.path.isfile(input_path):
            target_files = [input_path]
        elif os.path.isdir(input_path):
            all_exts = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS
            target_files = [
                os.path.join(input_path, f) for f in sorted(os.listdir(input_path))
                if os.path.isfile(os.path.join(input_path, f))
                and os.path.splitext(f)[1].lower() in all_exts
            ]
        else:
            messagebox.showerror("오류", "유효하지 않은 경로입니다.")
            return
        
        if not target_files:
            messagebox.showwarning("파일 없음", "처리할 영상/오디오 파일이 없습니다.")
            return
        
        model_size = self.stt_model_var.get()
        lang = self.stt_lang_var.get()
        model_id = WHISPER_MODELS.get(model_size, WHISPER_MODELS["base"])
        
        if not messagebox.askyesno("자막 생성 확인",
                f"총 {len(target_files)}개 파일의 자막을 생성합니다.\n"
                f"모델: {model_size} / 언어: {lang}\n계속하시겠습니까?"):
            return
        
        self.set_all_buttons_state("disabled")
        self.progress_bar.config(mode="determinate")
        self.progress_var.set(0)
        
        self.log(f"━━━ 자막 생성 (STT) 시작 ({len(target_files)}개 파일) ━━━", tag="header")
        self.log(f"  엔진: MLX Whisper", tag="info")
        self.log(f"  모델: {model_size} ({model_id})", tag="info")
        self.log(f"  언어: {lang}", tag="info")
        self.log(f"  저장: {out_dir}", tag="info")
        
        def stt_task():
            try:
                self.status_var.set(f"모델 '{model_size}' 로딩 중...")
                self.log(f"  모델 로딩 중...", tag="info")
                load_t0 = time.time()
                import mlx_whisper
                load_elapsed = time.time() - load_t0
                self.log(f"  모델 준비 완료 ({self._elapsed_str(load_elapsed)})", tag="success")
                
                total = len(target_files)
                ok_count = 0
                fails = []
                batch_t0 = time.time()
                
                for idx, fpath in enumerate(target_files, 1):
                    fname = os.path.basename(fpath)
                    base = os.path.splitext(fname)[0]
                    self.status_var.set(f"[{idx}/{total}] {fname} 음성 인식 중...")
                    self.log(f"  [{idx}/{total}] {fname} 처리 시작...", tag="info")
                    file_t0 = time.time()
                    
                    try:
                        lang_param = None if lang == "auto" else lang
                        
                        result = mlx_whisper.transcribe(
                            fpath,
                            path_or_hf_repo=model_id,
                            language=lang_param,
                        )
                        
                        srt_path = os.path.join(out_dir, f"{base}.srt")
                        segments = result.get("segments", [])
                        with open(srt_path, "w", encoding="utf-8") as srt_file:
                            for seg_idx, seg in enumerate(segments, 1):
                                start_time = self._format_srt_time(seg["start"])
                                end_time = self._format_srt_time(seg["end"])
                                text = seg["text"].strip()
                                srt_file.write(f"{seg_idx}\n")
                                srt_file.write(f"{start_time} --> {end_time}\n")
                                srt_file.write(f"{text}\n\n")
                        
                        file_elapsed = time.time() - file_t0
                        ok_count += 1
                        self.log(f"  [{idx}/{total}] ✅ {fname} → {len(segments)}개 구간 | {self._elapsed_str(file_elapsed)}", tag="success")
                    except Exception as e:
                        file_elapsed = time.time() - file_t0
                        fails.append(fname)
                        self.log(f"  [{idx}/{total}] ❌ {fname} 실패 ({self._elapsed_str(file_elapsed)}): {str(e)[:80]}", tag="error")
                    
                    self.progress_var.set(idx / total * 100)
                
                batch_elapsed = time.time() - batch_t0
                self.status_var.set("자막 생성 완료!")
                self.log(f"━━━ 자막 생성 완료: {ok_count}/{total} 성공 | 총 소요: {self._elapsed_str(batch_elapsed)} ━━━", tag="header")
                messagebox.showinfo("결과", f"성공: {ok_count}/{total}\n총 소요: {self._elapsed_str(batch_elapsed)}")
                
            except Exception as e:
                self.status_var.set("자막 생성 실패")
                self.log(f"  ❌ 치명적 오류: {str(e)}", tag="error")
                messagebox.showerror("오류", str(e))
            finally:
                self.set_all_buttons_state("normal")
        
        threading.Thread(target=stt_task, daemon=True).start()
    
    # ===============================================
    # YouTube 자막 추출 탭 UI 구성
    # ===============================================
    def _build_youtube_tab(self, parent):
        self.yt_output_dir = tk.StringVar()
        self.yt_lang_var = tk.StringVar(value="ko")
        self.yt_auto_sub_var = tk.BooleanVar(value=True)
        
        # URL 입력 영역 (Entry + Listbox 조합 - macOS IME 호환)
        tk.Label(parent, text="YouTube URL 입력:", font=("Arial", 11, "bold")).pack(anchor="w")
        
        # 상단: Entry(한줄 입력) + 추가 버튼
        input_row = tk.Frame(parent)
        input_row.pack(fill="x", pady=3)
        
        self.yt_url_entry = tk.Entry(input_row, font=("Courier", 11))
        self.yt_url_entry.pack(side="left", fill="x", expand=True, padx=(0, 5))
        self.yt_url_entry.insert(0, "여기에 URL 붙여넣기 (⌘V)")
        self.yt_url_entry.bind("<FocusIn>", lambda e: (
            self.yt_url_entry.delete(0, tk.END) 
            if self.yt_url_entry.get().startswith("여기에") else None
        ))
        self.yt_url_entry.bind("<Return>", lambda e: self._yt_add_url())
        
        tk.Button(input_row, text="➕ 추가", width=8, command=self._yt_add_url).pack(side="left", padx=2)
        tk.Button(input_row, text="� 붙여넣기+추가", width=14, command=self._yt_paste_and_add).pack(side="left", padx=2)
        
        # 중간: URL 리스트 표시
        tk.Label(parent, text="추가된 URL 목록:", font=("Arial", 10)).pack(anchor="w", pady=(5, 0))
        list_frame = tk.Frame(parent)
        list_frame.pack(fill="x", pady=3)
        
        self.yt_url_listbox = tk.Listbox(list_frame, height=4, font=("Courier", 10), selectmode="extended")
        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=self.yt_url_listbox.yview)
        self.yt_url_listbox.config(yscrollcommand=scrollbar.set)
        self.yt_url_listbox.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # 리스트 관리 버튼
        list_btn = tk.Frame(parent)
        list_btn.pack(fill="x", pady=2)
        tk.Button(list_btn, text="🗑 선택 삭제", command=self._yt_remove_selected).pack(side="left", padx=2)
        tk.Button(list_btn, text="🗑 전체 비우기", command=lambda: self.yt_url_listbox.delete(0, tk.END)).pack(side="left", padx=2)
        tk.Label(list_btn, text="(Enter키로도 추가 가능)", fg="#888", font=("Arial", 9)).pack(side="right")
        
        # 저장 폴더
        tk.Label(parent, text="자막 저장 폴더:", font=("Arial", 11, "bold")).pack(anchor="w", pady=(8, 0))
        f2 = tk.Frame(parent); f2.pack(fill="x", pady=3)
        tk.Entry(f2, textvariable=self.yt_output_dir).pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Button(f2, text="폴더 선택", command=self.yt_browse_output).pack(side="right")
        
        # 옵션 영역
        opt_frame = tk.LabelFrame(parent, text="옵션", padx=10, pady=8)
        opt_frame.pack(fill="x", pady=8)
        
        tk.Label(opt_frame, text="자막 언어:").grid(row=0, column=0, sticky="w", padx=5)
        ttk.Combobox(opt_frame, textvariable=self.yt_lang_var,
                     values=["ko", "en", "ja", "zh", "es", "fr", "de"], width=8, state="readonly").grid(row=0, column=1, padx=5)
        
        tk.Checkbutton(opt_frame, text="자동 생성 자막 포함", variable=self.yt_auto_sub_var).grid(row=0, column=2, padx=(20, 5))
        
        info = "• 유튜브 영상에 포함된 자막(수동/자동생성)을 SRT로 다운로드\n• 자막이 없는 영상은 건너뜁니다"
        tk.Label(opt_frame, text=info, justify="left", fg="#666", font=("Arial", 9)).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(5, 0))
        
        # 실행 버튼
        bf = tk.Frame(parent); bf.pack(pady=10)
        tk.Button(bf, text="▶ YouTube 자막 추출", width=22, height=2, bg="#FF0000", fg="white",
                  font=("Arial", 11, "bold"), command=self.extract_youtube_subs).pack()
    
    def yt_browse_output(self):
        d = filedialog.askdirectory(title="자막 저장 폴더 선택")
        if d: self.yt_output_dir.set(d)
    
    def _yt_add_url(self):
        url = self.yt_url_entry.get().strip()
        if url and not url.startswith("여기에"):
            self.yt_url_listbox.insert(tk.END, url)
            self.yt_url_entry.delete(0, tk.END)
            
    def _yt_paste_and_add(self):
        try:
            clipboard = subprocess.check_output(['pbpaste'], text=True).strip()
            if clipboard:
                for line in clipboard.splitlines():
                    url = line.strip()
                    if url:
                        self.yt_url_listbox.insert(tk.END, url)
        except (subprocess.CalledProcessError, FileNotFoundError):
            try:
                clipboard = self.root.clipboard_get().strip()
                if clipboard:
                    for line in clipboard.splitlines():
                        url = line.strip()
                        if url:
                            self.yt_url_listbox.insert(tk.END, url)
            except tk.TclError:
                messagebox.showinfo("알림", "클립보드에 텍스트가 없습니다.")
                
    def _yt_remove_selected(self):
        selection = self.yt_url_listbox.curselection()
        for index in reversed(selection):
            self.yt_url_listbox.delete(index)
            
    # ===============================================
    # YouTube 자막 추출 실행
    # ===============================================
    def extract_youtube_subs(self):
        """yt-dlp를 사용하여 YouTube 영상의 자막을 SRT로 추출합니다."""
        urls = self.yt_url_listbox.get(0, tk.END)
        out_dir = self.yt_output_dir.get()
        
        if not urls:
            messagebox.showwarning("필수 확인", "YouTube URL을 하나 이상 추가해주세요.")
            return
        if not out_dir:
            messagebox.showwarning("필수 확인", "저장 폴더를 선택해주세요.")
            return
            
        urls = list(urls)
        
        lang = self.yt_lang_var.get()
        use_auto = self.yt_auto_sub_var.get()
        
        if not messagebox.askyesno("YouTube 자막 추출",
                f"총 {len(urls)}개 URL의 자막을 추출합니다.\n"
                f"언어: {lang} / 자동자막: {'포함' if use_auto else '제외'}\n계속하시겠습니까?"):
            return
        
        self.set_all_buttons_state("disabled")
        self.progress_bar.config(mode="determinate")
        self.progress_var.set(0)
        
        self.log(f"━━━ YouTube 자막 추출 시작 ({len(urls)}개 URL) ━━━", tag="header")
        self.log(f"  언어: {lang} | 자동자막: {'포함' if use_auto else '제외'}", tag="info")
        self.log(f"  저장: {out_dir}", tag="info")
        
        def yt_task():
            total = len(urls)
            ok_count = 0
            fails = []
            batch_t0 = time.time()
            
            for idx, url in enumerate(urls, 1):
                self.status_var.set(f"[{idx}/{total}] 자막 추출 중...")
                self.log(f"  [{idx}/{total}] {url}", tag="info")
                file_t0 = time.time()
                
                try:
                    # yt-dlp 명령어 구성
                    cmd = [
                        self._find_ytdlp(),
                        "--skip-download",           # 영상은 다운로드하지 않음
                        "--write-subs",              # 수동 자막 다운로드
                        "--sub-langs", lang,         # 자막 언어
                        "--sub-format", "srt",       # SRT 형식
                        "--convert-subs", "srt",     # SRT로 변환
                        "-o", os.path.join(out_dir, "%(title)s.%(ext)s"),
                    ]
                    
                    # 자동 생성 자막 포함 옵션
                    if use_auto:
                        cmd.insert(3, "--write-auto-subs")
                    
                    cmd.append(url)
                    
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
                    file_elapsed = time.time() - file_t0
                    
                    if proc.returncode == 0:
                        # 자막 파일이 실제로 생성되었는지 확인
                        if "has no subtitles" in proc.stderr and "writing" not in proc.stderr.lower():
                            self.log(f"           ⚠️ 자막 없음 ({self._elapsed_str(file_elapsed)})", tag="error")
                            fails.append(f"{url[:50]}... (자막 없음)")
                        else:
                            ok_count += 1
                            self.log(f"           ✅ 완료 ({self._elapsed_str(file_elapsed)})", tag="success")
                    else:
                        self.log(f"           ❌ 실패 ({self._elapsed_str(file_elapsed)})", tag="error")
                        err_msg = proc.stderr[-150:] if proc.stderr else "알 수 없는 오류"
                        self.log(f"           오류: {err_msg}", tag="error")
                        fails.append(f"{url[:50]}...")
                        
                except subprocess.TimeoutExpired:
                    self.log(f"           ❌ 시간 초과 (120초)", tag="error")
                    fails.append(f"{url[:50]}... (시간 초과)")
                except Exception as e:
                    self.log(f"           ❌ 오류: {str(e)[:80]}", tag="error")
                    fails.append(f"{url[:50]}...")
                
                self.progress_var.set(idx / total * 100)
            
            batch_elapsed = time.time() - batch_t0
            self.status_var.set("YouTube 자막 추출 완료!")
            self.log(f"━━━ YouTube 자막 완료: {ok_count}/{total} 성공 | 총 소요: {self._elapsed_str(batch_elapsed)} ━━━", tag="header")
            messagebox.showinfo("결과", f"성공: {ok_count}/{total}\n총 소요: {self._elapsed_str(batch_elapsed)}")
            self.set_all_buttons_state("normal")
        
        threading.Thread(target=yt_task, daemon=True).start()
    
    def _find_ytdlp(self):
        """yt-dlp 실행 경로를 찾습니다 (가상환경 우선)."""
        venv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "bin", "yt-dlp")
        if os.path.isfile(venv_path):
            return venv_path
        return "yt-dlp"  # 시스템 PATH에서 찾기
    
    @staticmethod
    def _format_srt_time(seconds):
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds - int(seconds)) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

if __name__ == "__main__":
    root = tk.Tk()
    app = MediaExtractorApp(root)
    root.mainloop()
