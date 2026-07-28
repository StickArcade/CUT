import customtkinter as ctk
from tkinter import filedialog
import subprocess
import os
import json
import threading
import cv2
from video_player import VideoPlayer
from ffmpeg_export import record_segment, stop_segment, save_final_shorts, capture_image_crop, record_desktop_screen
from timeline import Timeline

class CropStudioApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.config_dir = os.path.expanduser("~/.Cut")
        os.makedirs(self.config_dir, exist_ok=True)
        self.config_file = os.path.join(self.config_dir, "config.cfg")
        
        cfg = self.carregar_config()

        self.title("CropStudio - Multi Format Editor Pro")
        
        saved_geometry = cfg.get("geometry", "")
        if saved_geometry:
            try: self.geometry(saved_geometry)
            except: self.attributes('-zoomed', True)
        else:
            try: self.attributes('-zoomed', True)
            except: pass

        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)
        self.grid_columnconfigure(0, weight=1)

        self.velocidade_anterior = 5
        self.current_mode = "shorts" 

        # --- Menu Superior Esquerdo ---
        self.menu_frame = ctk.CTkFrame(self, height=40, fg_color="transparent")
        self.menu_frame.grid(row=0, column=0, padx=10, pady=(10, 0), sticky="ew")
        
        self.open_btn = ctk.CTkButton(self.menu_frame, text="📁 Abrir Arquivo", width=120, fg_color="#3b82f6", command=self.abrir_dialogo_video)
        self.open_btn.pack(side="left", padx=5)

        self.rec_screen_btn = ctk.CTkButton(self.menu_frame, text="🔴 Gravar Tela", width=130, fg_color="#ef4444", hover_color="#dc2626", command=self.iniciar_gravacao_desktop)
        self.rec_screen_btn.pack(side="left", padx=5)
        self.desktop_process = None

        self.mode_btn = ctk.CTkButton(self.menu_frame, text="📱 Modo: Shorts (9:16)", width=170, fg_color="#8b5cf6", hover_color="#7c3aed", command=self.alternar_modo_projeto)
        self.mode_btn.pack(side="left", padx=5)

        self.clear_btn = ctk.CTkButton(self.menu_frame, text="🗑️ Limpar Clipes", width=120, fg_color="#475569", hover_color="#334155", command=self.limpar_sessao_atual)
        self.clear_btn.pack(side="left", padx=5)

        self.close_btn = ctk.CTkButton(self.menu_frame, text="❌ Fechar", width=90, fg_color="#dc2626", hover_color="#b91c1c", command=self.fechar_programa)
        self.close_btn.pack(side="left", padx=5)

        # 1. Área do Vídeo / Mídia (Passando os sensores de clique na criação)[cite: 9]
        self.video_player = VideoPlayer(self)
        self.video_player.on_crop_drag_start_cb = self.on_crop_drag_start
        self.video_player.on_crop_drag_release_cb = self.on_crop_drag_release
        self.video_player.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")

        # 2. Controles
        self.controls_frame = ctk.CTkFrame(self, height=100)
        self.controls_frame.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")
        
        self.play_btn = ctk.CTkButton(self.controls_frame, text="Play / Pause", width=90, command=self.toggle_play)
        self.play_btn.pack(side="left", padx=5, pady=10)

        self.speed_down_btn = ctk.CTkButton(self.controls_frame, text="<<", width=40, fg_color="#334155", command=lambda: self.ajustar_velocidade(-1))
        self.speed_down_btn.pack(side="left", padx=(5, 2))

        self.speed_label = ctk.CTkLabel(self.controls_frame, text="05", font=("Arial", 12, "bold"), width=30)
        self.speed_label.pack(side="left", padx=1)

        self.speed_up_btn = ctk.CTkButton(self.controls_frame, text=">>", width=40, fg_color="#334155", command=lambda: self.ajustar_velocidade(1))
        self.speed_up_btn.pack(side="left", padx=(2, 5))
        
        self.zoom_in_v = ctk.CTkButton(self.controls_frame, text="🔍+ Vídeo", width=70, command=lambda: self.video_player.zoom_video(1.1))
        self.zoom_in_v.pack(side="left", padx=2)
        
        self.zoom_out_v = ctk.CTkButton(self.controls_frame, text="🔍- Vídeo", width=70, command=lambda: self.video_player.zoom_video(0.9))
        self.zoom_out_v.pack(side="left", padx=2)

        self.zoom_in_c = ctk.CTkButton(self.controls_frame, text="🔲+ Corte", width=70, command=lambda: self.video_player.crop_box.scale_box(1.05))
        self.zoom_in_c.pack(side="left", padx=2)

        self.zoom_out_c = ctk.CTkButton(self.controls_frame, text="🔲- Corte", width=70, command=lambda: self.video_player.crop_box.scale_box(0.95))
        self.zoom_out_c.pack(side="left", padx=2)

        self.timeline = Timeline(
            self.controls_frame, 
            on_scrub=self.video_player.seek, 
            get_frame_callback=self.video_player.get_frame_at_percentage,
            get_multiple_frames_callback=self.video_player.get_multiple_frames_at_intervals
        )
        self.timeline.pack(side="left", fill="x", expand=True, padx=10)
        
        self.video_player.progress_callback = self.timeline.set_progress

        self.right_frame = ctk.CTkFrame(self.controls_frame, fg_color="transparent")
        self.right_frame.pack(side="right", padx=10, pady=10)

        self.clips_label = ctk.CTkLabel(self.right_frame, text="Clipes: 0", font=("Arial", 11, "bold"), text_color="#38bdf8")
        self.clips_label.pack(side="left", padx=5)

        self.time_label = ctk.CTkLabel(self.right_frame, text="00:00 / 00:00", font=("Arial", 12, "bold"))
        self.time_label.pack(side="left", padx=8)

        self.led_canvas = ctk.CTkCanvas(self.right_frame, width=20, height=20, bg="#2b2b2b", highlightthickness=0)
        self.led_canvas.pack(side="left", padx=5)
        self.led_circle = self.led_canvas.create_oval(2, 2, 18, 18, fill="gray", outline="")
        
        self.is_recording = False
        self.led_state = True
        self.segment_files = []
        self.segment_index = 0
        self.temp_video_folder = ""
        self.recorded_regions = []
        self.record_start_sec = 0.0
        self.active_render_threads = 0
        
        self._was_playing_before_drag = False
        self._was_recording_before_drag = False

        self.print_btn = ctk.CTkButton(self.right_frame, text="📸 Print", fg_color="#10b981", hover_color="#059669", width=75, command=self.tirar_print_midia)
        self.print_btn.pack(side="left", padx=3)

        self.export_btn = ctk.CTkButton(self.right_frame, text="Gravar (F9)", fg_color="green", width=95, command=self.toggle_gravacao)
        self.export_btn.pack(side="left", padx=3)

        self.progress_bar = ctk.CTkProgressBar(self.right_frame, mode="indeterminate", width=100, fg_color="#334155", progress_color="#fbbf24")
        self.progress_bar.set(0)

        self.save_btn = ctk.CTkButton(self.right_frame, text="Salvar Projeto", fg_color="blue", width=105, state="disabled", command=self.salvar_shorts)
        self.save_btn.pack(side="left", padx=3)

        self.bind("<F9>", lambda event: self.toggle_gravacao())
        self.bind("<space>", lambda event: self.toggle_play())
        self.bind("<Left>", lambda event: self.pular_tempo(-5.0))
        self.bind("<Right>", lambda event: self.pular_tempo(5.0))
        self.bind("<Escape>", lambda event: self.fechar_programa())
        self.protocol("WM_DELETE_WINDOW", self.fechar_programa)

        try:
            self.setup_temp_folder()
            self.video_player.set_speed(0) 
            self.video_player.speed_level = 5
            self.atualizar_contador()
        except Exception as e:
            print(f"Aviso na inicialização: {e}")

    def _native_file_dialog(self, title, initialdir, mode="open", defaultextension=".mp4"):
        if not initialdir or initialdir == os.path.expanduser("~"):
            user = os.environ.get("USER", "pinguim")
            if os.path.exists(f"/media/{user}"):
                initialdir = f"/media/{user}"
            elif os.path.exists("/media"):
                initialdir = "/media"
            elif os.path.exists("/mnt"):
                initialdir = "/mnt"

        try:
            if mode == "open":
                res = subprocess.run(["zenity", "--file-selection", f"--filename={initialdir}/", f"--title={title}"], stdout=subprocess.PIPE, text=True)
            else:
                res = subprocess.run(["zenity", "--file-selection", "--save", "--confirm-overwrite", f"--filename={initialdir}/projeto{defaultextension}", f"--title={title}"], stdout=subprocess.PIPE, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
            elif res.returncode != 0: 
                return ""
        except FileNotFoundError:
            pass

        try:
            if mode == "open":
                res = subprocess.run(["kdialog", "--getopenfilename", initialdir, f"--title={title}"], stdout=subprocess.PIPE, text=True)
            else:
                res = subprocess.run(["kdialog", "--getsavefilename", initialdir, f"--title={title}"], stdout=subprocess.PIPE, text=True)
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
            elif res.returncode != 0: 
                return ""
        except FileNotFoundError:
            pass

        if mode == "open":
            return filedialog.askopenfilename(title=title, initialdir=initialdir)
        else:
            return filedialog.asksaveasfilename(title=title, initialdir=initialdir, defaultextension=defaultextension)

    def atualizar_status_botoes(self):
        num = len(self.segment_files)
        
        if self.active_render_threads > 0:
            self.clips_label.configure(text=f"Processando... ({self.active_render_threads})", text_color="#fbbf24")
            self.save_btn.configure(state="disabled", text="Aguarde...")
            
            if not self.progress_bar.winfo_ismapped():
                self.progress_bar.pack(side="left", padx=5, before=self.save_btn)
                self.progress_bar.start()
        else:
            self.clips_label.configure(text=f"Clipes: {num}", text_color="#38bdf8")
            
            if self.progress_bar.winfo_ismapped():
                self.progress_bar.stop()
                self.progress_bar.pack_forget()

            if num > 0:
                self.save_btn.configure(state="normal", text="Salvar Projeto")
            else:
                self.save_btn.configure(state="disabled", text="Salvar Projeto")

    def iniciar_gravacao_desktop(self):
        desktop_video_path = os.path.join(os.path.expanduser("~/.Cut"), "sessao_gravada.mp4")
        if self.desktop_process is None:
            self.desktop_process = record_desktop_screen(desktop_video_path)
            self.rec_screen_btn.configure(text="⏹️ Parar Gravação", fg_color="#b91c1c")
        else:
            self.desktop_process.terminate()
            self.desktop_process.wait()
            self.desktop_process = None
            self.rec_screen_btn.configure(text="🔴 Gravar Tela", fg_color="#ef4444")
            
            self.after(1500, lambda: self._carregar_pos_gravacao(desktop_video_path))

    def _carregar_pos_gravacao(self, path):
        if os.path.exists(path):
            self.setup_temp_folder(keep_existing=False)
            self.video_player.load_media(path)
            self.timeline.load_track_thumbnails()
            self.atualizar_status_botoes()

    def limpar_sessao_atual(self):
        if self.active_render_threads > 0:
            print("Aviso: Aguarde os clipes terminarem de processar antes de limpar.")
            return
            
        self.setup_temp_folder(keep_existing=False)
        self.recorded_regions = []
        self.timeline.set_cut_regions([])
        self.atualizar_status_botoes()
        print("Sessão limpa. Todos os clipes e marcações temporários removidos.")

    def alternar_modo_projeto(self):
        if self.current_mode == "shorts":
            self.current_mode = "horizontal"
            self.mode_btn.configure(text="💻 Modo: Horizontal (16:9)", fg_color="#0d9488", hover_color="#0f766e")
            if self.video_player and self.video_player.crop_box:
                self.video_player.crop_box.set_aspect_ratio(16 / 9)
        else:
            self.current_mode = "shorts"
            self.mode_btn.configure(text="📱 Modo: Shorts (9:16)", fg_color="#8b5cf6", hover_color="#7c3aed")
            if self.video_player and self.video_player.crop_box:
                self.video_player.crop_box.set_aspect_ratio(9 / 16)

    def ajustar_velocidade(self, delta):
        novo_nivel = self.video_player.set_speed(delta)
        self.speed_label.configure(text=f"{novo_nivel:02d}")

    # ==============================================================
    # LÓGICA DE CORTE DINÂMICO AO CLICAR E ARRASTAR A CAIXA (BLINDADA)
    # ==============================================================
    def on_crop_drag_start(self):
        """Ao clicar na caixa: Pausa o vídeo e corta a gravação somente se houver um trecho ativo."""
        self._was_playing_before_drag = self.video_player.is_playing
        self._was_recording_before_drag = self.is_recording
        
        if self._was_playing_before_drag:
            self.video_player.pause()
            
        # Trava de segurança: só chama o toggle_gravacao se já houver clipes iniciados na sessão
        if self._was_recording_before_drag and len(self.segment_files) > 0:
            self.toggle_gravacao()

    def on_crop_drag_release(self):
        """Ao soltar a caixa: Retoma a gravação e solta o play do vídeo[cite: 9]."""
        def resume_actions():
            if getattr(self, '_was_recording_before_drag', False):
                if not self.is_recording:
                    self.toggle_gravacao()
            
            if getattr(self, '_was_playing_before_drag', False):
                self.video_player.play()
                
        self.after(50, resume_actions)

    def pular_tempo(self, segundos):
        if not self.video_player.is_image and self.video_player.cap and self.video_player.total_frames > 0:
            fps = self.video_player.base_fps if self.video_player.base_fps > 0 else 30
            current_frame = self.video_player.cap.get(cv2.CAP_PROP_POS_FRAMES)
            new_sec = max(0.0, min((current_frame / fps) + segundos, self.video_player.total_frames / fps))
            target_frame = int(new_sec * fps)
            self.video_player.cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
            self.video_player.show_frame()
            if self.timeline: self.timeline.set_progress((target_frame / self.video_player.total_frames) * 100)

    def carregar_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r") as f: return json.load(f)
            except: pass
        return {}

    def salvar_config(self):
        try:
            cfg = {"geometry": self.geometry(), "last_dir": getattr(self, "last_dir", os.path.expanduser("~"))}
            with open(self.config_file, "w") as f: json.dump(cfg, f)
        except: pass

    def formatar_tempo(self, segundos):
        return f"{int(segundos // 60):02d}:{int(segundos % 60):02d}"

    def atualizar_contador(self):
        if not self.video_player.is_image and self.video_player.cap and self.video_player.total_frames > 0:
            curr = self.video_player.cap.get(cv2.CAP_PROP_POS_FRAMES) / (self.video_player.base_fps or 30)
            total = self.video_player.total_frames / (self.video_player.base_fps or 30)
            self.time_label.configure(text=f"{self.formatar_tempo(curr)} / {self.formatar_tempo(total)}")
        self.after(200, self.atualizar_contador)

    def setup_temp_folder(self, keep_existing=False):
        base_dir = os.path.expanduser("~/.Cut")
        self.temp_video_folder = os.path.join(base_dir, "cortes", "temp_sessao")
        os.makedirs(self.temp_video_folder, exist_ok=True)
        
        if not keep_existing:
            for f in os.listdir(self.temp_video_folder):
                try: os.remove(os.path.join(self.temp_video_folder, f))
                except: pass
            self.segment_files = []
            self.segment_index = 0
            self.recorded_regions = []
        else:
            existing_parts = [f for f in os.listdir(self.temp_video_folder) if f.startswith("part_") and f.endswith(".mp4")]
            self.segment_index = len(existing_parts)

    def abrir_dialogo_video(self):
        cfg = self.carregar_config()
        initial_dir = cfg.get("last_dir", os.path.expanduser("~"))
        
        caminho_arquivo = self._native_file_dialog(title="Selecionar Vídeo ou Imagem", initialdir=initial_dir, mode="open")
        
        if caminho_arquivo:
            self.last_dir = os.path.dirname(caminho_arquivo)
            self.salvar_config()
            
            manter = len(self.segment_files) > 0
            self.setup_temp_folder(keep_existing=manter)
            
            self.video_player.load_media(caminho_arquivo)
            self.timeline.load_track_thumbnails()
            self.atualizar_status_botoes()

    def toggle_play(self):
        if not self.video_player.is_image:
            self.video_player.pause() if self.video_player.is_playing else self.video_player.play()

    def _animar_led(self):
        if self.is_recording:
            self.led_canvas.itemconfig(self.led_circle, fill="red" if self.led_state else "#400000")
            self.led_state = not self.led_state
            self.after(500, self._animar_led)

    def tirar_print_midia(self):
        if self.video_player.video_path == "" or self.video_player.crop_box is None: return
        cx1, cy1, cx2, cy2 = self.video_player.crop_box.get_coordinates()
        vb = self.video_player.canvas.coords(self.video_player.video_border_id)
        orig = (self.video_player.orig_width, self.video_player.orig_height)
        curr = (self.video_player.cap.get(cv2.CAP_PROP_POS_FRAMES) / self.video_player.base_fps) if not self.video_player.is_image and self.video_player.cap else None

        cfg = self.carregar_config()
        initial_dir = cfg.get("last_dir", os.path.expanduser("~"))
        
        dest = self._native_file_dialog(title="Salvar Print...", initialdir=initial_dir, mode="save", defaultextension=".png")
        if dest:
            capture_image_crop(self.video_player.video_path, dest, (cx1, cy1, cx2, cy2), vb, orig, timestamp_sec=curr)
            try: subprocess.Popen(["mpv", dest])
            except: pass

    def toggle_gravacao(self):
        """Alterna a gravação de novos trechos ao apertar F9, sem salvar automaticamente."""
        if self.video_player.is_image: return

        if self.is_recording:
            current_frame = self.video_player.cap.get(cv2.CAP_PROP_POS_FRAMES) if self.video_player.cap else 0
            total_f = self.video_player.total_frames if self.video_player.total_frames > 0 else 1
            current_sec = current_frame / self.video_player.base_fps if self.video_player.base_fps > 0 else 0.0
            duration = current_sec - self.record_start_sec
            
            if duration > 0.1 and self.segment_files:
                end_pct = (current_frame / total_f) * 100
                start_pct = (self.record_start_frame / total_f) * 100
                self.recorded_regions.append((start_pct, end_pct))
                self.timeline.set_cut_regions(self.recorded_regions)

                cx1, cy1, cx2, cy2 = self.video_player.crop_box.get_coordinates()
                vb = self.video_player.canvas.coords(self.video_player.video_border_id)
                orig = (self.video_player.orig_width, self.video_player.orig_height)
                output_part = self.segment_files[-1]
                input_file = self.video_player.video_path
                start_sec = self.record_start_sec

                self.active_render_threads += 1
                self.atualizar_status_botoes()

                def processar_recorte_async():
                    try:
                        record_segment(input_file, output_part, (cx1, cy1, cx2, cy2), vb, orig, start_sec, duration)
                    finally:
                        self.active_render_threads -= 1
                        self.after(0, self.atualizar_status_botoes)

                threading.Thread(target=processar_recorte_async, daemon=True).start()

            self.is_recording = False
            self.led_canvas.itemconfig(self.led_circle, fill="gray")
            self.export_btn.configure(text="Gravar (F9)", fg_color="green")
        else:
            if self.video_player.video_path == "" or self.video_player.crop_box is None: return
                
            current_frame = self.video_player.cap.get(cv2.CAP_PROP_POS_FRAMES) if self.video_player.cap else 0
            self.record_start_sec = current_frame / self.video_player.base_fps if self.video_player.base_fps > 0 else 0.0
            self.record_start_frame = current_frame
            
            self.segment_index += 1
            part_name = os.path.join(self.temp_video_folder, f"part_{self.segment_index}.mp4")
            self.segment_files.append(part_name)
            
            self.is_recording = True
            self.export_btn.configure(text="Parar Trecho (F9)", fg_color="red")
            self._animar_led()
            
            if not self.video_player.is_playing:
                self.video_player.play()

    def salvar_shorts(self):
        if self.is_recording: self.toggle_gravacao()
        
        if self.active_render_threads > 0:
            print("Aguarde a finalização do processamento dos recortes para salvar!")
            return

        cfg = self.carregar_config()
        initial_dir = cfg.get("last_dir", os.path.expanduser("~"))

        dest = self._native_file_dialog(title="Salvar Projeto...", initialdir=initial_dir, mode="save", defaultextension=".mp4")
        if not dest:
            self.atualizar_status_botoes()
            return

        self.led_canvas.itemconfig(self.led_circle, fill="gray")
        self.export_btn.configure(text="Gravar (F9)", state="normal", fg_color="green")
        self.save_btn.configure(text="Salvando...", state="disabled")
        
        if not self.progress_bar.winfo_ismapped():
            self.progress_bar.pack(side="left", padx=5, before=self.save_btn)
            self.progress_bar.start()
        
        def on_done(path):
            self.after(0, lambda: self.save_btn.configure(text="Salvar Projeto", state="normal"))
            self.after(0, self.atualizar_status_botoes)
            try: subprocess.Popen(["mpv", path])
            except: pass

        save_final_shorts(dest, self.segment_files, self.temp_video_folder, on_complete=on_done)

    def fechar_programa(self):
        self.salvar_config()
        if self.desktop_process:
            try: self.desktop_process.terminate()
            except: pass
        if self.video_player.cap: self.video_player.cap.release()
        if self.video_player.cap_preview: self.video_player.cap_preview.release()
        stop_segment()
        self.destroy()