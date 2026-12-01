# fanoscript-tiktok-ad

سكربت بايثون يصمّم إعلان تيك توك عمودي (1080×1920) لمتجر **Fano Store** بتصميم جرافيكي نظيف — بدون أي صور مولّدة بالذكاء الاصطناعي.
السكربت يسحب الصور الحقيقية من [fanoscript.com](https://fanoscript.com/)، ويركّبها مع عناوين عربية متصلة وحركات انتقال، ويزامن المشاهد مع ملف الصوت `content.mp3`، ثم يُخرج الفيديو النهائي في `output/tiktok_ad.mp4`.

## المميزات

- **سحب تلقائي للصور** من الموقع (البنرات والشعار) مع حذف المكرر وتجاهل الصور الوهمية (الأفاتار والصور الفارغة)، وحفظها مؤقتاً للعمل بدون إنترنت.
- **تصميم احترافي**: خلفية متدرجة بألوان هوية المتجر (بنفسجي/وردي)، وبطاقات بزوايا دائرية وظلال، وشارات (chips)، وزر دعوة لاتخاذ إجراء (CTA)، وشريط تقدّم.
- **حركات ناعمة**: ظهور تدريجي، وصعود للنصوص، وتكبير بطيء (Ken Burns) للصور، ونبض لزر الطلب.
- **دعم كامل للعربية**: حروف متصلة عبر `arabic-reshaper` واتجاه من اليمين لليسار عبر `python-bidi`، مع خط **Vazirmatn** المرفق (يدعم العربية واللاتينية، برخصة OFL).
- **مزامنة مع الصوت**: توقيتات المشاهد في `config.py`، وتُمدَّد أو تُضغط تلقائياً لتنتهي مع نهاية `content.mp3`.

## هيكل المشروع

```
fanoscript-tiktok-ad/
├── config.py            # كل الإعدادات: المسارات، الألوان، الخطوط، المشاهد والتوقيتات
├── main.py              # نقطة التشغيل: سحب ← تصميم ← بناء الفيديو
├── requirements.txt
├── src/
│   ├── scraper.py       # سحب الصور من fanoscript.com وتصنيفها (banner/logo/square)
│   ├── designer.py      # رسم طبقات التصميم بـ Pillow + تشكيل النص العربي
│   └── video_builder.py # التحريك والمونتاج والتصدير بـ MoviePy
├── assets/
│   ├── fonts/           # خط Vazirmatn + ملف الرخصة OFL.txt
│   └── images/          # الصور المسحوبة (تُنشأ تلقائياً)
└── output/
    ├── previews/        # صورة ثابتة لكل مشهد للمراجعة السريعة
    └── tiktok_ad.mp4    # الفيديو النهائي
```

## المتطلبات

- Python 3.10 أو أحدث
- [FFmpeg](https://ffmpeg.org/) (تستخدمه MoviePy للتصدير؛ يُثبَّت عادةً تلقائياً مع `imageio-ffmpeg`)

## التثبيت

```bash
git clone https://github.com/<your-username>/fanoscript-tiktok-ad.git
cd fanoscript-tiktok-ad
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
```

## الاستخدام

1. ضع ملف الصوت باسم `content.mp3` في جذر المشروع (بجانب `config.py`).
2. شغّل:

```bash
python main.py
```

خيارات إضافية:

| الأمر | الوظيفة |
|---|---|
| `python main.py --previews-only` | يرسم صور المعاينة فقط في `output/previews/` (سريع جداً) |
| `python main.py --preview 5` | يصدّر أول 5 ثوانٍ فقط لتجربة الحركة |
| `python main.py --refresh` | يعيد تحميل الصور من الموقع بدل استخدام النسخة المحفوظة |
| `python main.py --audio voice.mp3` | يستخدم ملف صوت آخر |
| `python main.py --output out.mp4` | يغيّر مسار الإخراج |
| `python -m src.scraper` | يشغّل السحب وحده ويطبع الصور |

إذا لم يوجد `content.mp3`، يُصدَّر الفيديو بدون صوت حسب التوقيتات المكتوبة في الإعدادات.

## تعديل النصوص والتوقيتات

كل المشاهد في `SCENES` داخل `config.py`:

```python
{
    "kind": "feature",                         # hero | feature | cta
    "start": 3.5, "end": 7.5,                  # بالثواني، حسب الكلام في content.mp3
    "image": {"kind": "banner", "index": 1},   # أي صورة من الصور المسحوبة
    "focus_x": 0.5,                            # الجزء الظاهر من البنر العريض (0 يسار — 1 يمين)
    "title": "اشتراكات ديسكورد نيترو",
    "subtitle": "تفعيل فوري وضمان كامل المدة",
    "chips": ["تفعيل فوري", "ضمان كامل"],
}
```

- اضبط `start` و`end` لكل مشهد بحيث يظهر العنوان مع الجملة المناسبة في التسجيل الصوتي.
- `FIT_TIMINGS_TO_AUDIO = True` يجعل التوقيتات نسبية، فتتمدد كلها لتطابق طول الصوت. إذا كتبت توقيتات دقيقة بالثانية من الصوت نفسه، اجعلها `False`.
- ترتيب الصور وأنواعها موجود في `assets/images/manifest.json` بعد أول تشغيل.

## ملاحظات

- الألوان والخطوط في `COLORS` و`FONTS` داخل `config.py`.
- يستخدم السكربت محرك تخطيط Pillow الأساسي (`Layout.BASIC`) عن قصد، حتى لا يُشكَّل النص مرتين إذا كانت مكتبة Raqm مثبتة.
- الصور والعلامات التجارية الظاهرة في الإعلان مملوكة لأصحابها، ويستخدمها السكربت لإعلان المتجر نفسه.
- الخط: [Vazirmatn](https://github.com/rastikerdar/vazirmatn) — SIL Open Font License 1.1 (`assets/fonts/OFL.txt`).
