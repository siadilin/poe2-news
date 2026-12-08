# แจ้งเตือนข่าว PoE2 เข้า Discord (ฟรี ไม่ต้องมีเซิร์ฟเวอร์)

ส่งเข้าห้อง Discord อัตโนมัติทุก ~15 นาที:
- 🛠️ **Patch Notes และ Hotfix** จากฟอรัม GGG (สรุปภาษาไทยด้วย AI ได้ ถ้าใส่ Gemini key)
- 📢 **ประกาศจาก GGG** (ลีกใหม่, ตัวละครใหม่, FAQ ฯลฯ) จาก Steam
- 🔎 **เวอร์ชันใหม่บน poe2db** (ข้อมูลที่ขุดจากไฟล์เกม มักมาก่อน patch notes)

ไม่ต้องสร้างบอท ไม่ต้องเปิดคอมทิ้งไว้ ไม่ต้องผูกบัตร ใช้ GitHub รันให้ฟรี

---

## ขั้นที่ 1: สร้าง Webhook ใน Discord (1 นาที)
1. ในเซิร์ฟเวอร์ของคุณ: **Server Settings → Integrations → Webhooks → New Webhook**
2. ตั้งชื่อ (เช่น `PoE2 News`) และเลือกห้องที่จะให้แจ้งเตือน
3. กด **Copy Webhook URL** เก็บไว้ (ห้ามให้ใครเห็น ใครมี URL นี้ส่งข้อความเข้าห้องได้)

## ขั้นที่ 2: เอาไฟล์ขึ้น GitHub (3 นาที)
1. สมัคร/ล็อกอิน https://github.com
2. มุมขวาบน **+ → New repository** → ตั้งชื่อ เช่น `poe2-news` → เลือก **Public** → **Create repository**
   (Public ใช้ GitHub Actions ฟรีไม่จำกัด และ URL ลับจะเก็บใน Secrets ไม่มีใครเห็น)
3. ในหน้า repo ใหม่ กดลิงก์ **uploading an existing file**
4. เปิดโฟลเดอร์ `poe2-news-notifier` ในเครื่อง เลือก**ทุกอย่างข้างใน** (รวมโฟลเดอร์ `.github`) แล้วลากไปวางในหน้าเว็บ → **Commit changes**
5. เช็คว่าใน repo มีไฟล์ `.github/workflows/poe2-news.yml` ถ้าไม่มี (บางเบราว์เซอร์ไม่อัปโฟลเดอร์ที่ขึ้นต้นด้วยจุด):
   กด **Add file → Create new file** พิมพ์ชื่อ `.github/workflows/poe2-news.yml` แล้วคัดลอกเนื้อหาไฟล์นั้นมาวาง → **Commit changes**

## ขั้นที่ 3: ใส่ค่าลับ (1 นาที)
ใน repo: **Settings → Secrets and variables → Actions → New repository secret**

| Name | ค่า | จำเป็นไหม |
|---|---|---|
| `DISCORD_WEBHOOK_URL` | URL จากขั้นที่ 1 (หลายห้องคั่นด้วย `,`) | ✅ |
| `GEMINI_API_KEY` | key ฟรีจาก https://aistudio.google.com/apikey: patch notes จะมีสรุปภาษาไทย | ไม่จำเป็น |
| `DISCORD_ROLE_ID` | ID ของ role ที่จะแท็ก (Discord: User Settings → Advanced → เปิด Developer Mode แล้วคลิกขวาที่ role → Copy Role ID) | ไม่จำเป็น |

## ขั้นที่ 4: เปิดใช้และทดสอบ
1. แท็บ **Actions** (ถ้ามีปุ่ม "I understand my workflows, go ahead and enable them" ให้กด)
2. เลือก **PoE2 news** ทางซ้าย → **Run workflow** → ติ๊ก **Send a test message to Discord** → **Run workflow**
   รอ ~30 วินาที ในห้อง Discord ควรมีข้อความ "✅ ตัวแจ้งเตือน PoE2 เชื่อมต่อสำเร็จ"
3. กด **Run workflow** อีกครั้งแบบ**ไม่ติ๊ก** เพื่อให้จำข่าวเก่าทั้งหมดไว้ (ครั้งแรกจะไม่แจ้งย้อนหลัง)

เสร็จแล้ว ต่อจากนี้ GitHub จะเช็คเองทุก ~15 นาที

---

## ข้อควรรู้
- GitHub อาจรันช้ากว่ากำหนดไปบ้าง (บางครั้ง 5–20 นาที) ช่วงที่คนใช้ GitHub เยอะ
- GitHub จะปิดตัวตั้งเวลาเอง ถ้า repo ไม่มีความเคลื่อนไหว 60 วัน: ตัวนี้บันทึกไฟล์ `state.json` อย่างน้อยทุก 30 วันกันไว้แล้ว ถ้าวันไหนแจ้งเตือนเงียบนาน ให้เข้าแท็บ Actions ดูว่ามีปุ่มให้ Enable ไหม
- สรุปภาษาไทยทำโดย AI อาจคลาดเคลื่อน ข้อความแจ้งเตือนมีลิงก์ฉบับเต็มเสมอ
- ถ้าวันหนึ่ง GGG ย้ายบอร์ด patch notes (เช่น หลัง 1.0) ให้แก้ `PATCH_FORUM_URL` ใน `notify.py`

## ทดสอบในเครื่องตัวเอง (ไม่จำเป็น)
```powershell
$env:DISCORD_WEBHOOK_URL="ใส่ URL"; python notify.py --dry-run
```
