# حاسبة تخزين كاميرات CCTV — CCTV Storage Calculator

مشروع تعليمي صغير يعمل دون اتصال، بُني بمساعدة الذكاء الاصطناعي لتعلّم
أساسيات تخطيط أنظمة المراقبة: تقدير عرض النطاق اللازم للتسجيل وحجم
التخزين المطلوب لفترة احتفاظ معينة، مع دعم RAID وهامش أمان.

A small educational, offline Python tool (built with AI assistance) that
estimates CCTV recording bandwidth and storage for a retention period,
with RAID and safety-margin support. It does not connect to any real
camera or recorder; all input is a local CSV with sample data.

## المدخلات — Input

ملف CSV بأعمدة:

| العمود | المعنى |
| --- | --- |
| `name` | اسم مجموعة الكاميرات |
| `count` | عدد الكاميرات |
| `bitrate_mbps` | معدل البت لكل كاميرا (Mbps) |
| `hours_per_day` | ساعات التسجيل يومياً (افتراضي 24) |
| `motion_percent` | نسبة زمن الحركة عند التسجيل بالحركة (افتراضي 100) |

انظر `examples/cameras.csv` لبيانات تجريبية.

## التشغيل — Usage

```bash
python3 cctv_storage.py examples/cameras.csv --days 30
python3 cctv_storage.py examples/cameras.csv --days 30 --raid 5 --disks 6 --disk-tb 8
python3 cctv_storage.py examples/cameras.csv --days 14 --margin 15
```

المخرجات: عدد الكاميرات، ذروة عرض النطاق (Mbps)، حجم التسجيل اليومي،
التخزين الصافي المطلوب لفترة الاحتفاظ مع هامش الأمان، التخزين الخام بعد
حساب RAID، وعدد الأقراص عند تحديد حجم القرص.

## ملاحظات — Notes

- الحساب بالوحدات العشرية (1 TB = 1000 GB) كما تُوسم سعات الأقراص.
- معدل البت الفعلي يتغير حسب المشهد والترميز (H.264/H.265) والإعدادات،
  لذا النتيجة تقدير تعليمي؛ تحقق دائماً بحاسبة الشركة المصنّعة للمسجّل.
- مستويات RAID المدعومة: 0 و1 و5 و6 و10.

## الاختبارات — Tests

```bash
python3 -m unittest discover -s tests
```

10 اختبارات تغطي حساب الحجم اليومي، أثر ساعات التسجيل والحركة، فترة
الاحتفاظ وهامش الأمان، نسب RAID الصالحة والتحقق منها، عدد الأقراص،
وقراءة CSV ورفض المدخلات غير الصالحة.
