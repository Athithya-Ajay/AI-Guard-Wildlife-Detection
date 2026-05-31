import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from tkinter import colorchooser, font
from PIL import Image, ImageTk
import cv2
import numpy as np
from tensorflow.keras.models import load_model
import pygame
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import threading
import datetime
import os
import time
import json
import matplotlib
matplotlib.use("TkAgg")
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import matplotlib.pyplot as plt
from collections import deque
import warnings
import serial
import serial.tools.list_ports
warnings.filterwarnings('ignore')

# Initialize pygame mixer for sound
pygame.mixer.init()

class WildlifeMonitoringSystem:
    def __init__(self, root):
        self.root = root
        self.root.title("Wildlife Animal Prediction and Repelling System")
        self.root.geometry("1600x900")  # Increased window size
        
        # Set colorful background
        self.root.configure(bg='#2E4053')
        
        # Animal colors for graph
        self.animal_colors = ['#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', 
                             '#FFEAA7', '#DDA0DD', '#98D8C8', '#F7DC6F']
        
        # Arduino serial connection
        self.arduino = None
        self.arduino_port = None
        self.arduino_connected = False
        
        # Load model and labels
        self.load_model_and_labels()
        
        # Camera variables
        self.camera = None
        self.is_camera_running = False
        self.current_prediction = ""
        self.current_confidence = 0
        self.prediction_history = deque(maxlen=50)
        
        # Video recording variables
        self.video_writer = None
        self.recording = False
        self.recording_start_time = None
        self.capture_after_prediction = False
        
        # Email settings
        self.sender_email = "myprojectiot397@gmail.com"
        self.sender_password = "ztqftxgyzbfmhmem"
        self.receiver_email = self.load_receiver_email()
        
        # Sound directory
        self.sound_dir = "animal_sounds"
        self.create_sound_directory()
        
        # Video storage
        self.video_dir = "captured_videos"
        self.create_video_directory()
        
        # Setup GUI
        self.setup_gui()
        
        # Prediction cooldown to avoid spam
        self.last_prediction_time = 0
        self.prediction_cooldown = 5  # seconds
        
        # High confidence threshold (96%)
        self.confidence_threshold = 96.0
        
        # Auto-connect to Arduino on startup
        self.auto_connect_arduino()
        
    def auto_connect_arduino(self):
        """Automatically find and connect to Arduino"""
        try:
            ports = serial.tools.list_ports.comports()
            arduino_ports = []
            
            for port in ports:
                # Look for Arduino in port description
                if 'arduino' in port.description.lower() or 'usb' in port.description.lower():
                    arduino_ports.append(port.device)
            
            if arduino_ports:
                # Try to connect to the first Arduino found
                for port in arduino_ports:
                    if self.connect_arduino(port):
                        break
            else:
                self.log_message("No Arduino found. Please connect Arduino and click 'Connect Arduino'", "WARNING")
                
        except Exception as e:
            self.log_message(f"Auto-connect failed: {str(e)}", "ERROR")
    
    def connect_arduino(self, port=None):
        """Connect to Arduino on specified port or auto-detect"""
        try:
            if port is None:
                # Auto-detect Arduino port
                ports = serial.tools.list_ports.comports()
                for p in ports:
                    if 'arduino' in p.description.lower() or 'usb' in p.description.lower():
                        port = p.device
                        break
            
            if port:
                self.arduino = serial.Serial(port, 9600, timeout=1)
                time.sleep(2)  # Wait for Arduino to reset
                self.arduino_connected = True
                self.arduino_port = port
                self.log_message(f"Connected to Arduino on {port}", "SUCCESS")
                self.update_arduino_status(True)
                return True
            else:
                self.log_message("Could not find Arduino. Check connection.", "ERROR")
                return False
                
        except Exception as e:
            self.log_message(f"Arduino connection error: {str(e)}", "ERROR")
            self.arduino_connected = False
            self.update_arduino_status(False)
            return False
    
    def disconnect_arduino(self):
        """Disconnect from Arduino"""
        try:
            if self.arduino and self.arduino.is_open:
                self.arduino.close()
            self.arduino_connected = False
            self.arduino_port = None
            self.log_message("Disconnected from Arduino", "WARNING")
            self.update_arduino_status(False)
        except Exception as e:
            self.log_message(f"Error disconnecting Arduino: {str(e)}", "ERROR")
    
    def send_to_arduino(self, value):
        """Send value to Arduino to trigger relay"""
        if self.arduino_connected and self.arduino and self.arduino.is_open:
            try:
                self.arduino.write(f"{value}\n".encode())
                self.log_message(f"Sent signal '{value}' to Arduino - Relay activated for 3 seconds", "SUCCESS")
                return True
            except Exception as e:
                self.log_message(f"Error sending to Arduino: {str(e)}", "ERROR")
                return False
        else:
            self.log_message("Arduino not connected. Cannot send signal.", "WARNING")
            return False
    
    def update_arduino_status(self, connected):
        """Update Arduino status display"""
        if connected:
            self.arduino_status_label.config(text="● CONNECTED", fg="#27AE60")
            self.arduino_port_label.config(text=f"Port: {self.arduino_port}", fg="#27AE60")
            self.connect_arduino_btn.config(text="Disconnect Arduino", bg="#E74C3C", command=self.disconnect_arduino)
        else:
            self.arduino_status_label.config(text="○ DISCONNECTED", fg="#E74C3C")
            self.arduino_port_label.config(text="Port: None", fg="#E74C3C")
            self.connect_arduino_btn.config(text="Connect Arduino", bg="#27AE60", command=self.manual_connect_arduino)
    
    def manual_connect_arduino(self):
        """Manually connect to Arduino"""
        if self.arduino_connected:
            self.disconnect_arduino()
        else:
            # Try to auto-detect first
            if not self.connect_arduino():
                # If auto-detect fails, ask user to select port
                ports = serial.tools.list_ports.comports()
                if ports:
                    port_list = [p.device for p in ports]
                    # Create a simple selection dialog
                    self.show_port_selection(port_list)
                else:
                    messagebox.showerror("Error", "No serial ports found. Check Arduino connection.")
    
    def show_port_selection(self, ports):
        """Show port selection dialog"""
        port_window = tk.Toplevel(self.root)
        port_window.title("Select Arduino Port")
        port_window.geometry("300x200")
        port_window.configure(bg='#2E4053')
        
        tk.Label(port_window, text="Select Arduino Port:", 
                bg='#2E4053', fg='white', font=('Arial', 12)).pack(pady=10)
        
        port_var = tk.StringVar()
        for port in ports:
            tk.Radiobutton(port_window, text=port, variable=port_var, 
                          value=port, bg='#2E4053', fg='white',
                          selectcolor='#2E4053').pack(pady=5)
        
        def connect_selected():
            if port_var.get():
                port_window.destroy()
                self.connect_arduino(port_var.get())
            else:
                messagebox.showwarning("Warning", "Please select a port")
        
        tk.Button(port_window, text="Connect", command=connect_selected,
                 bg='#27AE60', fg='white', font=('Arial', 10, 'bold'),
                 padx=20, pady=5).pack(pady=20)
    
    def load_model_and_labels(self):
        """Load the trained model and class labels"""
        try:
            self.model = load_model("keras_Model.h5", compile=False)
            with open("labels.txt", "r") as f:
                self.class_names = [line.strip() for line in f.readlines()]
            print("Model and labels loaded successfully")
            print(f"Loaded {len(self.class_names)} classes: {self.class_names}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load model/labels: {str(e)}")
            self.root.quit()
    
    def create_sound_directory(self):
        """Create directory for animal sounds if it doesn't exist"""
        if not os.path.exists(self.sound_dir):
            os.makedirs(self.sound_dir)
            self.create_sample_sounds()
    
    def create_sample_sounds(self):
        """Create sample sound files (replace with actual animal sounds)"""
        animals = [
            "Asiatic Lion", "Bengal Tiger", "Indian Bison", "Indian Elephant",
            "Indian Leopard", "Indian Giant Squirrel", "Sloth Bear", "Spotted Deer"
        ]
        
        for animal in animals:
            sound_file = os.path.join(self.sound_dir, f"{animal.lower().replace(' ', '_')}.wav")
            if not os.path.exists(sound_file):
                self.create_silent_wav(sound_file, duration=2)
    
    def create_silent_wav(self, filename, duration=2):
        """Create a silent WAV file as placeholder"""
        import wave
        import struct
        
        sample_rate = 44100
        frames = int(duration * sample_rate)
        
        with wave.open(filename, 'w') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            
            # Generate silent frames
            for _ in range(frames):
                value = 0
                data = struct.pack('<h', value)
                wav_file.writeframesraw(data)
    
    def create_video_directory(self):
        """Create directory for captured videos"""
        if not os.path.exists(self.video_dir):
            os.makedirs(self.video_dir)
    
    def load_receiver_email(self):
        """Load receiver email from config file"""
        config_file = "email_config.json"
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                config = json.load(f)
                return config.get('receiver_email', '')
        return ""
    
    def save_receiver_email(self, email):
        """Save receiver email to config file"""
        config_file = "email_config.json"
        with open(config_file, 'w') as f:
            json.dump({'receiver_email': email}, f)
        self.receiver_email = email
        messagebox.showinfo("Success", "Email saved successfully!")
    
    def setup_gui(self):
        """Setup the graphical user interface"""
        
        # Create main container
        main_container = tk.Frame(self.root, bg='#2E4053')
        main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Title Frame
        title_frame = tk.Frame(main_container, bg='#34495E', height=60)
        title_frame.pack(fill=tk.X, pady=(0, 10))
        title_frame.pack_propagate(False)
        
        title_label = tk.Label(title_frame, 
                               text="WILDLIFE ANIMAL PREDICTION AND REPELLING SYSTEM",
                               font=('Arial', 18, 'bold'),
                               bg='#34495E',
                               fg='#F39C12')
        title_label.pack(expand=True)
        
        # Create three columns with adjusted sizes
        left_column = tk.Frame(main_container, bg='#2E4053', width=450)
        left_column.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 5))
        left_column.pack_propagate(False)
        
        center_column = tk.Frame(main_container, bg='#2E4053')
        center_column.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        
        right_column = tk.Frame(main_container, bg='#2E4053', width=450)
        right_column.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False, padx=(5, 0))
        right_column.pack_propagate(False)
        
        # Setup each column
        self.setup_left_panel(left_column)
        self.setup_center_panel(center_column)
        self.setup_right_panel(right_column)
    
    def setup_left_panel(self, parent):
        """Setup left panel with controls and large image display"""
        
        # Control Panel
        control_frame = tk.LabelFrame(parent, text="CONTROL PANEL", 
                                      font=('Arial', 12, 'bold'),
                                      bg='#34495E', fg='#ECF0F1',
                                      relief=tk.RAISED, borderwidth=2)
        control_frame.pack(fill=tk.X, padx=5, pady=5)
        
        # Camera Controls
        cam_frame = tk.Frame(control_frame, bg='#34495E')
        cam_frame.pack(fill=tk.X, padx=10, pady=10)
        
        self.start_cam_btn = tk.Button(cam_frame, 
                                       text="START CAMERA",
                                       command=self.start_camera,
                                       bg='#27AE60', fg='white',
                                       font=('Arial', 10, 'bold'),
                                       padx=10, pady=5)
        self.start_cam_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_cam_btn = tk.Button(cam_frame,
                                      text="STOP CAMERA",
                                      command=self.stop_camera,
                                      bg='#E74C3C', fg='white',
                                      font=('Arial', 10, 'bold'),
                                      padx=10, pady=5,
                                      state=tk.DISABLED)
        self.stop_cam_btn.pack(side=tk.LEFT, padx=5)
        
        # Arduino Control Section
        arduino_frame = tk.LabelFrame(control_frame, text="ARDUINO CONTROL",
                                      bg='#34495E', fg='#F39C12',
                                      font=('Arial', 10, 'bold'))
        arduino_frame.pack(fill=tk.X, padx=10, pady=10)
        
        # Arduino status display
        status_row = tk.Frame(arduino_frame, bg='#34495E')
        status_row.pack(fill=tk.X, padx=5, pady=5)
        
        tk.Label(status_row, text="Status:", bg='#34495E', fg='#ECF0F1',
                font=('Arial', 9, 'bold')).pack(side=tk.LEFT)
        
        self.arduino_status_label = tk.Label(status_row, text="○ DISCONNECTED",
                                             bg='#34495E', fg='#E74C3C',
                                             font=('Arial', 9, 'bold'))
        self.arduino_status_label.pack(side=tk.LEFT, padx=5)
        
        port_row = tk.Frame(arduino_frame, bg='#34495E')
        port_row.pack(fill=tk.X, padx=5, pady=5)
        
        tk.Label(port_row, text="Port:", bg='#34495E', fg='#ECF0F1',
                font=('Arial', 9)).pack(side=tk.LEFT)
        
        self.arduino_port_label = tk.Label(port_row, text="Port: None",
                                           bg='#34495E', fg='#E74C3C',
                                           font=('Arial', 9))
        self.arduino_port_label.pack(side=tk.LEFT, padx=5)
        
        # Connect button
        self.connect_arduino_btn = tk.Button(arduino_frame,
                                             text="Connect Arduino",
                                             command=self.manual_connect_arduino,
                                             bg='#27AE60', fg='white',
                                             font=('Arial', 9, 'bold'),
                                             padx=10, pady=3)
        self.connect_arduino_btn.pack(pady=5)
        
        # Test relay button
        test_relay_btn = tk.Button(arduino_frame,
                                   text="TEST RELAY (3 sec)",
                                   command=lambda: self.send_to_arduino(1),
                                   bg='#E67E22', fg='white',
                                   font=('Arial', 9, 'bold'),
                                   padx=10, pady=3)
        test_relay_btn.pack(pady=5)
        
        # Image Upload
        upload_frame = tk.Frame(control_frame, bg='#34495E')
        upload_frame.pack(fill=tk.X, padx=10, pady=10)
        
        upload_btn = tk.Button(upload_frame,
                               text="UPLOAD IMAGE FOR PREDICTION",
                               command=self.upload_image,
                               bg='#3498DB', fg='white',
                               font=('Arial', 10, 'bold'),
                               padx=10, pady=5)
        upload_btn.pack(fill=tk.X)
        
        # Email Settings
        email_frame = tk.LabelFrame(control_frame, text="EMAIL SETTINGS",
                                    bg='#34495E', fg='#F39C12',
                                    font=('Arial', 10, 'bold'))
        email_frame.pack(fill=tk.X, padx=10, pady=10)
        
        tk.Label(email_frame, text="Receiver Email:",
                bg='#34495E', fg='#ECF0F1').pack(anchor=tk.W, padx=5, pady=2)
        
        email_entry_frame = tk.Frame(email_frame, bg='#34495E')
        email_entry_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.email_entry = tk.Entry(email_entry_frame, width=25,
                                   font=('Arial', 10))
        self.email_entry.pack(side=tk.LEFT, padx=(0, 5))
        self.email_entry.insert(0, self.receiver_email)
        
        save_email_btn = tk.Button(email_entry_frame,
                                  text="SAVE",
                                  command=self.save_email,
                                  bg='#F39C12', fg='black',
                                  font=('Arial', 8, 'bold'))
        save_email_btn.pack(side=tk.LEFT)
        
        # Confidence Threshold Display
        threshold_frame = tk.Frame(control_frame, bg='#34495E')
        threshold_frame.pack(fill=tk.X, padx=10, pady=5)
        
        tk.Label(threshold_frame, text="Confidence Threshold:",
                bg='#34495E', fg='#ECF0F1',
                font=('Arial', 9, 'bold')).pack(side=tk.LEFT)
        
        tk.Label(threshold_frame, text="96%",
                bg='#34495E', fg='#F39C12',
                font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=5)
        
        # Large Uploaded Image Display
        upload_display_frame = tk.LabelFrame(parent, text="UPLOADED IMAGE",
                                            bg='#34495E', fg='#3498DB',
                                            font=('Arial', 12, 'bold'),
                                            relief=tk.RAISED, borderwidth=2)
        upload_display_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Create a canvas with scrollbars for large images
        canvas_frame = tk.Frame(upload_display_frame, bg='#2C3E50')
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Add scrollbars
        h_scrollbar = tk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL)
        v_scrollbar = tk.Scrollbar(canvas_frame, orient=tk.VERTICAL)
        
        self.image_canvas = tk.Canvas(canvas_frame, 
                                      bg='#2C3E50',
                                      highlightthickness=0,
                                      xscrollcommand=h_scrollbar.set,
                                      yscrollcommand=v_scrollbar.set)
        
        h_scrollbar.config(command=self.image_canvas.xview)
        v_scrollbar.config(command=self.image_canvas.yview)
        
        # Grid layout
        self.image_canvas.grid(row=0, column=0, sticky="nsew")
        h_scrollbar.grid(row=1, column=0, sticky="ew")
        v_scrollbar.grid(row=0, column=1, sticky="ns")
        
        canvas_frame.grid_rowconfigure(0, weight=1)
        canvas_frame.grid_columnconfigure(0, weight=1)
        
        # Frame inside canvas to hold the image
        self.image_frame = tk.Frame(self.image_canvas, bg='#2C3E50')
        self.image_canvas.create_window((0, 0), window=self.image_frame, anchor="nw")
        
        # Label to display image
        self.upload_label = tk.Label(self.image_frame, bg='#2C3E50')
        self.upload_label.pack()
        
        # Status
        status_frame = tk.Frame(parent, bg='#34495E')
        status_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.status_label = tk.Label(status_frame,
                                     text="Status: Ready",
                                     font=('Arial', 10),
                                     bg='#34495E', fg='#3498DB')
        self.status_label.pack()
    
    def setup_center_panel(self, parent):
        """Setup center panel with video feed at original size"""
        
        # Video Feed - No resizing, show at original camera size
        video_frame = tk.LabelFrame(parent, text="LIVE CAMERA FEED",
                                   font=('Arial', 12, 'bold'),
                                   bg='#2C3E50', fg='#E74C3C',
                                   relief=tk.RAISED, borderwidth=2)
        video_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Create a frame to hold the video at original size
        video_container = tk.Frame(video_frame, bg='#2C3E50')
        video_container.pack(expand=True)
        
        self.video_label = tk.Label(video_container, bg='#2C3E50')
        self.video_label.pack()
        
        # Prediction Display
        pred_frame = tk.LabelFrame(parent, text="CURRENT PREDICTION",
                                   bg='#34495E', fg='#2ECC71',
                                   font=('Arial', 12, 'bold'))
        pred_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.prediction_label = tk.Label(pred_frame,
                                         text="No prediction yet",
                                         font=('Arial', 16, 'bold'),
                                         bg='#34495E', fg='#ECF0F1')
        self.prediction_label.pack(pady=10)
        
        self.confidence_label = tk.Label(pred_frame,
                                         text="Confidence: 0%",
                                         font=('Arial', 14),
                                         bg='#34495E', fg='#F39C12')
        self.confidence_label.pack(pady=5)
        
        # Action Buttons
        action_frame = tk.Frame(parent, bg='#2E4053')
        action_frame.pack(fill=tk.X, padx=5, pady=5)
        
        self.repel_btn = tk.Button(action_frame,
                                   text="PLAY REPELLING SOUND",
                                   command=self.play_repelling_sound,
                                   bg='#E67E22', fg='white',
                                   font=('Arial', 12, 'bold'),
                                   padx=10, pady=8,
                                   state=tk.DISABLED)
        self.repel_btn.pack(side=tk.LEFT, padx=5, expand=True, fill=tk.X)
        
        self.capture_btn = tk.Button(action_frame,
                                     text="CAPTURE AND SEND VIDEO",
                                     command=self.capture_and_send,
                                     bg='#9B59B6', fg='white',
                                     font=('Arial', 12, 'bold'),
                                     padx=10, pady=8,
                                     state=tk.DISABLED)
        self.capture_btn.pack(side=tk.LEFT, padx=5, expand=True, fill=tk.X)
    
    def setup_right_panel(self, parent):
        """Setup right panel with graph and logs"""
        
        # Graph Frame
        graph_frame = tk.LabelFrame(parent, text="PREDICTION ANALYSIS",
                                    font=('Arial', 12, 'bold'),
                                    bg='#34495E', fg='#3498DB',
                                    relief=tk.RAISED, borderwidth=2)
        graph_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Create matplotlib figure
        self.fig = Figure(figsize=(5, 4), dpi=80, facecolor='#34495E')
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor('#2C3E50')
        
        # Bar chart
        self.bars = self.ax.bar(range(len(self.class_names)), [0]*len(self.class_names),
                               color=self.animal_colors[:len(self.class_names)])
        
        # Add threshold line at 96%
        self.ax.axhline(y=96, color='#F39C12', linestyle='--', linewidth=2, 
                       label='96% Threshold')
        
        # Set x-axis labels
        short_names = [name.split()[-1] for name in self.class_names]
        self.ax.set_xticks(range(len(self.class_names)))
        self.ax.set_xticklabels(short_names, rotation=45, ha='right', 
                               fontsize=8, color='white')
        
        self.ax.set_ylabel('Confidence (%)', color='white', fontsize=10)
        self.ax.tick_params(axis='y', colors='white')
        self.ax.set_ylim(0, 100)
        self.ax.set_title('Prediction Confidence Distribution', 
                         color='#F39C12', fontsize=12, fontweight='bold')
        self.ax.legend(loc='upper right', facecolor='#34495E', 
                      labelcolor='white', fontsize=8)
        
        self.fig.tight_layout()
        
        # Create canvas
        self.canvas = FigureCanvasTkAgg(self.fig, graph_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Log Frame
        log_frame = tk.LabelFrame(parent, text="ACTIVITY LOG",
                                  font=('Arial', 10, 'bold'),
                                  bg='#34495E', fg='#2ECC71',
                                  relief=tk.RAISED, borderwidth=2)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        self.log_text = scrolledtext.ScrolledText(log_frame,
                                                  height=10,
                                                  width=40,
                                                  bg='#2C3E50',
                                                  fg='#ECF0F1',
                                                  font=('Consolas', 9))
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
    
    def log_message(self, message, msg_type="INFO"):
        """Add message to log"""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        
        # Color coding
        if msg_type == "ERROR":
            color = "#E74C3C"
        elif msg_type == "SUCCESS":
            color = "#27AE60"
        elif msg_type == "WARNING":
            color = "#F39C12"
        else:
            color = "#3498DB"
        
        self.log_text.insert(tk.END, f"[{timestamp}] ", "#ECF0F1")
        self.log_text.insert(tk.END, f"{message}\n", color)
        self.log_text.see(tk.END)
        
        # Configure tags
        self.log_text.tag_config("#ECF0F1", foreground="#ECF0F1")
        self.log_text.tag_config("#E74C3C", foreground="#E74C3C")
        self.log_text.tag_config("#27AE60", foreground="#27AE60")
        self.log_text.tag_config("#F39C12", foreground="#F39C12")
        self.log_text.tag_config("#3498DB", foreground="#3498DB")
    
    def start_camera(self):
        """Start the camera feed"""
        try:
            self.camera = cv2.VideoCapture(0)
            if not self.camera.isOpened():
                raise Exception("Could not open camera")
            
            # Get original camera frame size
            self.cam_width = int(self.camera.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.cam_height = int(self.camera.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            self.is_camera_running = True
            self.start_cam_btn.config(state=tk.DISABLED)
            self.stop_cam_btn.config(state=tk.NORMAL)
            
            self.log_message(f"Camera started successfully (Original size: {self.cam_width}x{self.cam_height})", "SUCCESS")
            self.status_label.config(text="Status: Camera Running", fg="#27AE60")
            
            # Start video processing thread
            self.process_video()
            
        except Exception as e:
            messagebox.showerror("Camera Error", str(e))
            self.log_message(f"Camera error: {str(e)}", "ERROR")
    
    def stop_camera(self):
        """Stop the camera feed"""
        self.is_camera_running = False
        if self.camera:
            self.camera.release()
        
        self.start_cam_btn.config(state=tk.NORMAL)
        self.stop_cam_btn.config(state=tk.DISABLED)
        
        self.log_message("Camera stopped", "WARNING")
        self.status_label.config(text="Status: Camera Stopped", fg="#E74C3C")
    
    def process_video(self):
        """Process video frames in a separate thread"""
        def process():
            while self.is_camera_running:
                ret, frame = self.camera.read()
                if ret:
                    # Process frame for prediction
                    self.analyze_frame(frame)
                    
                    # Display frame at original size
                    self.display_frame(frame)
                    
                    # Handle video recording
                    if self.recording:
                        self.record_frame(frame)
                
                time.sleep(0.03)  # ~30 FPS
        
        thread = threading.Thread(target=process, daemon=True)
        thread.start()
    
    def analyze_frame(self, frame):
        """Analyze frame for animal prediction - only if confidence > 96%"""
        try:
            # Preprocess image
            img = cv2.resize(frame, (224, 224))
            img_array = np.asarray(img, dtype=np.float32).reshape(1, 224, 224, 3)
            img_array = (img_array / 127.5) - 1
            
            # Predict
            predictions = self.model.predict(img_array, verbose=0)[0]
            
            # Get top prediction
            index = np.argmax(predictions)
            confidence = predictions[index] * 100
            
            # Update graph regardless of confidence
            self.root.after(0, self.update_graph, predictions * 100)
            
            # Only trigger actions if confidence > 96%
            if confidence > self.confidence_threshold:
                current_time = time.time()
                class_name = self.class_names[index].strip()
                
                # Check cooldown
                if current_time - self.last_prediction_time > self.prediction_cooldown:
                    self.last_prediction_time = current_time
                    self.current_prediction = class_name
                    self.current_confidence = confidence
                    
                    # Update GUI
                    self.root.after(0, self.update_prediction_display, class_name, confidence)
                    
                    # Log prediction
                    self.root.after(0, self.log_message, 
                                   f"HIGH CONFIDENCE DETECTION: {class_name} ({confidence:.1f}%)", "SUCCESS")
                    
                    # Send signal to Arduino to trigger relay
                    self.send_to_arduino(1)
                    
                    # Auto-play repelling sound
                    self.root.after(0, self.play_repelling_sound)
                    
                    # Auto-capture video
                    self.root.after(0, self.start_video_capture)
            else:
                # Log low confidence detections occasionally
                if np.random.random() < 0.01:  # 1% chance to log
                    class_name = self.class_names[index].strip()
                    self.root.after(0, self.log_message, 
                                   f"Low confidence detection: {class_name} ({confidence:.1f}%) - Below 96% threshold", 
                                   "WARNING")
                    
        except Exception as e:
            print(f"Analysis error: {e}")
    
    def display_frame(self, frame):
        """Display frame in GUI at original size"""
        try:
            # Convert frame for tkinter
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            
            # Keep original size - no resizing
            imgtk = ImageTk.PhotoImage(image=img)
            
            # Update label
            self.video_label.config(image=imgtk)
            self.video_label.image = imgtk
                
        except Exception as e:
            print(f"Display error: {e}")
    
    def update_prediction_display(self, class_name, confidence):
        """Update prediction labels"""
        self.prediction_label.config(text=f"Animal: {class_name}")
        self.confidence_label.config(text=f"Confidence: {confidence:.1f}%")
        self.repel_btn.config(state=tk.NORMAL)
        self.capture_btn.config(state=tk.NORMAL)
    
    def update_graph(self, predictions):
        """Update prediction graph"""
        for bar, height in zip(self.bars, predictions):
            bar.set_height(height)
        
        self.canvas.draw()
    
    def upload_image(self):
        """Upload and predict image"""
        file_path = filedialog.askopenfilename(
            filetypes=[("Image files", "*.jpg *.jpeg *.png *.bmp")]
        )
        
        if file_path:
            try:
                # Load and preprocess image
                img = cv2.imread(file_path)
                img = cv2.resize(img, (224, 224))
                img_array = np.asarray(img, dtype=np.float32).reshape(1, 224, 224, 3)
                img_array = (img_array / 127.5) - 1
                
                # Predict
                predictions = self.model.predict(img_array, verbose=0)[0]
                index = np.argmax(predictions)
                confidence = predictions[index] * 100
                
                class_name = self.class_names[index].strip()
                
                # Update graph
                self.update_graph(predictions * 100)
                
                # Check if confidence meets threshold
                if confidence > self.confidence_threshold:
                    # Update display
                    self.update_prediction_display(class_name, confidence)
                    
                    # Log
                    self.log_message(f"Image uploaded - HIGH CONFIDENCE: {class_name} ({confidence:.1f}%)", "SUCCESS")
                    
                    # Send signal to Arduino
                    self.send_to_arduino(1)
                    
                    # Auto-play repelling sound
                    self.play_repelling_sound()
                else:
                    self.log_message(f"Image uploaded - Low confidence: {class_name} ({confidence:.1f}%) - Below 96% threshold", "WARNING")
                    messagebox.showwarning("Low Confidence", 
                                         f"Detection confidence is {confidence:.1f}% (below 96% threshold)\n\n"
                                         f"Detected: {class_name}\n\n"
                                         f"Please try a clearer image.")
                
                # Display uploaded image in original size
                self.display_uploaded_image(file_path)
                
            except Exception as e:
                messagebox.showerror("Error", f"Failed to process image: {str(e)}")
                self.log_message(f"Image processing error: {str(e)}", "ERROR")
    
    def display_uploaded_image(self, file_path):
        """Display uploaded image in original size with scrollbars"""
        try:
            # Open image
            img = Image.open(file_path)
            
            # Keep original size
            imgtk = ImageTk.PhotoImage(img)
            
            # Update label
            self.upload_label.config(image=imgtk)
            self.upload_label.image = imgtk
            
            # Update scroll region
            self.image_frame.update_idletasks()
            self.image_canvas.config(scrollregion=self.image_canvas.bbox("all"))
            
            self.log_message(f"Image loaded: {os.path.basename(file_path)} (Original size: {img.width}x{img.height})", "INFO")
                
        except Exception as e:
            print(f"Upload display error: {e}")
    
    def play_repelling_sound(self):
        """Play repelling sound for detected animal"""
        if not self.current_prediction:
            messagebox.showwarning("Warning", "No animal detected yet!")
            return
        
        try:
            # Construct sound file path
            animal_key = self.current_prediction.lower().replace(' ', '_')
            sound_file = os.path.join(self.sound_dir, f"{animal_key}.wav")
            
            # Check if sound file exists
            if os.path.exists(sound_file):
                pygame.mixer.music.load(sound_file)
                pygame.mixer.music.play()
                self.log_message(f"Playing repelling sound for {self.current_prediction}", "INFO")
            else:
                self.log_message(f"Sound file not found for {self.current_prediction}", "WARNING")
                # Create a placeholder message
                messagebox.showinfo("Sound Not Found", 
                                   f"Please add sound file: {sound_file}")
                
        except Exception as e:
            self.log_message(f"Sound playback error: {str(e)}", "ERROR")
    
    def start_video_capture(self):
        """Start capturing video after prediction"""
        if not self.is_camera_running:
            self.log_message("Cannot capture: Camera not running", "WARNING")
            return
        
        self.capture_after_prediction = True
        self.recording = True
        self.recording_start_time = time.time()
        
        # Create video writer
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        animal_name = self.current_prediction.replace(' ', '_')
        filename = f"{self.video_dir}/detection_{animal_name}_{timestamp}.avi"
        
        fourcc = cv2.VideoWriter_fourcc(*'XVID')
        self.video_writer = cv2.VideoWriter(filename, fourcc, 20.0, (640, 480))
        
        self.log_message(f"Started recording: {self.current_prediction}", "INFO")
        
        # Stop after 3 seconds
        self.root.after(3000, self.stop_video_capture, filename)
    
    def stop_video_capture(self, filename):
        """Stop video capture and send email"""
        self.recording = False
        if self.video_writer:
            self.video_writer.release()
            self.video_writer = None
        
        self.log_message(f"Video captured: {os.path.basename(filename)}", "SUCCESS")
        
        # Send email
        self.send_email_with_video(filename)
    
    def record_frame(self, frame):
        """Record video frame"""
        if self.video_writer:
            # Resize frame to consistent size
            frame_resized = cv2.resize(frame, (640, 480))
            self.video_writer.write(frame_resized)
    
    def capture_and_send(self):
        """Manually capture and send video"""
        if not self.is_camera_running:
            messagebox.showwarning("Warning", "Please start camera first!")
            return
        
        if not self.current_prediction:
            messagebox.showwarning("Warning", "No animal detected yet!")
            return
        
        self.start_video_capture()
    
    def send_email_with_video(self, video_path):
        """Send email with video attachment"""
        if not self.receiver_email:
            self.log_message("No receiver email configured", "ERROR")
            messagebox.showwarning("Warning", "Please configure receiver email first!")
            return
        
        try:
            # Create email
            msg = MIMEMultipart()
            msg['From'] = self.sender_email
            msg['To'] = self.receiver_email
            msg['Subject'] = f"Wildlife Alert: {self.current_prediction} Detected (96%+ Confidence)"
            
            # Email body
            body = f"""
            HIGH CONFIDENCE WILDLIFE DETECTION ALERT
            
            Animal Detected: {self.current_prediction}
            Confidence: {self.current_confidence:.1f}% (Above 96% threshold)
            Time: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
            
            A 3-second video footage is attached.
            
            This is an automated alert from the Wildlife Monitoring System.
            """
            
            msg.attach(MIMEText(body, 'plain'))
            
            # Attach video
            with open(video_path, "rb") as attachment:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(attachment.read())
                encoders.encode_base64(part)
                
                filename = os.path.basename(video_path)
                part.add_header(
                    "Content-Disposition",
                    f"attachment; filename= {filename}",
                )
                msg.attach(part)
            
            # Send email
            server = smtplib.SMTP('smtp.gmail.com', 587)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            server.send_message(msg)
            server.quit()
            
            self.log_message(f"Email sent successfully to {self.receiver_email}", "SUCCESS")
            messagebox.showinfo("Success", "Email sent successfully!")
            
        except Exception as e:
            self.log_message(f"Email error: {str(e)}", "ERROR")
            messagebox.showerror("Email Error", str(e))
    
    def save_email(self):
        """Save receiver email"""
        email = self.email_entry.get().strip()
        if email:
            self.save_receiver_email(email)
            self.log_message(f"Email saved: {email}", "SUCCESS")
        else:
            messagebox.showwarning("Warning", "Please enter an email address")

def main():
    """Main function to run the application"""
    root = tk.Tk()
    app = WildlifeMonitoringSystem(root)
    root.mainloop()

if __name__ == "__main__":
    main()
