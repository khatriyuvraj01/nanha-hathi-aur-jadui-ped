# 🎬 नन्हा हाथी और जादुई पेड़ (The Little Elephant and the Magic Tree)

एक **60 सेकंड की 1080p (16:9, 30 fps) 3D एनिमेटेड हिंदी बच्चों की कहानी**, जो **4 ओपन-सोर्स GitHub टूल्स** से बनाई गई है:

1. **EdgeTTS (`edge-tts`)** — हिंदी न्यूरल पात्र आवाज़ें (गोलू, जादुई पेड़, चिड़िया, माँ हाथी और कथावाचक)
2. **Whisper (`faster-whisper`)** — हर हिंदी संवाद का शब्द-दर-शब्द (word-level) टाइमस्टैम्प और **SRT / VTT** सबटाइटल्स
3. **HyperFrames (`heygen-com/hyperframes`)** — HTML/CSS/GSAP कंपोज़िशन, स्मूथ Ken Burns कैमरा मूवमेंट, जादुई स्पार्कल्स और **कराओके-हाइलाइटेड हिंदी कैप्शन**
4. **FFmpeg** — ऑडियो मास्टरिंग (`loudnorm`), H.264/AAC 1080p वीडियो एन्कोडिंग और वैलिडेशन (`ffprobe`)

*(बोनस: वैकल्पिक Python/Pillow + FFmpeg रेंडरर भी `scripts/render_video.py` में शामिल है।)*

---

## 🎨 पात्रों की एकरूपता (Character Consistency)

| पात्र | डिज़ाइन | हिंदी आवाज़ (EdgeTTS) |
| :--- | :--- | :--- |
| **गोलू** | छोटा नीला-धूसर हाथी, बड़ी भूरी आँखें, गुलाबी कान | `hi-IN-SwaraNeural` (+22Hz, +6%) |
| **जादुई पेड़** | मुस्कुराता हुआ बड़ा पेड़, हरे पत्ते, चमकते सुनहरे फल | `hi-IN-MadhurNeural` (-16Hz, -10%) |
| **चिड़िया** | नीले-सफेद पंख और पीली चोंच | `hi-IN-SwaraNeural` (+38Hz, +10%) |
| **माँ हाथी** | बड़ी हाथी, गुलाबी फूलों वाली साड़ी (गोल्डन बॉर्डर) | `hi-IN-SwaraNeural` (-8Hz, -8%) |
| **कथावाचक** | कहानी सुनाने वाला सूत्रधार | `hi-IN-SwaraNeural` (-2Hz, -6%) |

---

## 📖 स्टोरीबोर्ड (6 Scenes × 10 sec = 60 sec)

| दृश्य | समय | शीर्षक | कैमरा मूवमेंट (GSAP/HyperFrames) | SFX |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 00–10s | गोलू का जंगल | ऊपर से नीचे टिल्ट व ज़ूम-इन | पक्षियों की आवाज़ |
| 2 | 10–20s | जादुई पेड़ | दाईं ओर स्मूथ पैन व पुश-इन | जादुई चमक |
| 3 | 20–30s | चिड़िया की परेशानी | कोमल क्लोज़-अप ज़ूम-इन | हल्की उदास चहक |
| 4 | 30–40s | गोलू की मदद | ऊपर की ओर लिफ्ट पैन | खुशी की घंटियाँ |
| 5 | 40–50s | सुनहरा इनाम | जादुई पुश-इन (सुनहरे फल पर) | सुनहरी चमक कॉर्ड |
| 6 | 50–60s | कहानी की सीख | फैमिली पुल-आउट + गोल्डन टाइटल कार्ड | समापन चाइम |

![Scene 1](assets/scenes/scene_1.jpg)
![Scene 2](assets/scenes/scene_2.jpg)
![Scene 3](assets/scenes/scene_3.jpg)
![Scene 4](assets/scenes/scene_4.jpg)
![Scene 5](assets/scenes/scene_5.jpg)
![Scene 6](assets/scenes/scene_6.jpg)

---

## ⚙️ लोकल मशीन पर चलाएं (Run Locally)

```bash
# 1. सिस्टम पैकेज (Ubuntu/Debian)
sudo apt-get update && sudo apt-get install -y ffmpeg fonts-noto-core fonts-noto-ui-core

# 2. Python पैकेज (EdgeTTS + faster-whisper)
pip install -r requirements.txt

# 3. HyperFrames headless Chrome सेटअप
npx --yes hyperframes@latest browser ensure

# 4. हिंदी आवाज़ें, BGM और SFX बनाएं (EdgeTTS + FFmpeg)
python scripts/generate_audio.py

# 5. Whisper से word-level टाइमस्टैम्प और SRT/VTT बनाएं
python scripts/align_whisper.py

# 6. HyperFrames HTML/CSS/GSAP कंपोज़िशन बनाएं
python scripts/build_hyperframes.py

# 7. HyperFrames + FFmpeg से फाइनल 1080p MP4 रेंडर करें
cd hyperframes_app
npx --yes hyperframes@latest render -o ../output/nanha_hathi_hyperframes_1080p.mp4 -f 30 -q looks -w 2
```

आउटपुट फाइलें:
- `output/nanha_hathi_hyperframes_1080p.mp4` — मुख्य **HyperFrames + Whisper + EdgeTTS + FFmpeg** 1080p MP4
- `audio/captions.srt` / `audio/captions.vtt` — YouTube/Reels सबटाइटल्स
- `audio/whisper_words.json` — शब्द-दर-शब्द टाइमस्टैम्प्स

---

## 🚀 GitHub Actions से रेंडर करें

1. रिपॉज़िटरी में **Actions** टैब खोलें।
2. **Render Animated Hindi Video (HyperFrames + FFmpeg + Whisper + EdgeTTS)** चुनें और **Run workflow** पर क्लिक करें।
3. पूरा होने पर Artifacts से **`nanha-hathi-aur-jadui-ped-1080p`** डाउनलोड करें।
