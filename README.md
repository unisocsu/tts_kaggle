# tts_kaggle

קריינות בעברית עם **Chatterbox Multilingual (v3)**, שרצה על GPU חינמי של Kaggle, עם אתר ב-GitHub Pages.

האתר שולח עבודה ל-GitHub Actions. ה-Workflow דוחף ל-Kaggle קרנל זמני, מחכה שיסיים, מוריד את הקול, וממיר ל-mp3. התוצאה נשמרת ב-branch בשם `results`, והאתר מציג ומנגן אותה.

```
האתר (Pages)  ->  workflow_dispatch  ->  GitHub Actions  ->  Kaggle GPU
      ^                                         |
      +------- branch "results" (mp3 + meta) <--+
```

## הגדרה חד-פעמית

1. **סודות הריפו** (כבר קיימים): `KAGGLE_USER_NAME` ו-`KAGGLE_KEY`. ה-Workflow תומך גם במפתח הישן מתוך `kaggle.json` וגם בטוקן החדש של Kaggle (`KGAT_...`) שמוזן באותו סוד `KAGGLE_KEY`; אין צורך להוסיף סוד חדש. אם משתמשים בטוקן החדש, `KAGGLE_USER_NAME` נשאר שם המשתמש של החשבון.
2. **GitHub Pages**: Settings, Pages, Source = **GitHub Actions**. אחרי הדחיפה הראשונה ל-`main` האתר יתפרס מ-`.github/workflows/pages.yml`, בכתובת `https://unisocsu.github.io/tts_kaggle/`.
3. **טוקן לאתר**: Settings, Developer settings, Fine-grained personal access tokens. בוחרים רק את הריפו הזה, עם הרשאות **Actions: Read and write** ו-**Contents: Read-only**. את הטוקן מדביקים באתר תחת "חיבור ל-GitHub". הוא נשמר רק בדפדפן שלכם.
4. **חשבון Kaggle**: צריך אימות טלפון, כדי ש-GPU ואינטרנט יהיו זמינים לקרנלים. המכסה החינמית של GPU מוגבלת בשעות לשבוע.

## שימוש

- כותבים טקסט, בוחרים סגנון (סיפור, בדיחה, רגוע, ניטרלי, דרמטי) ולוחצים "צור קריינות".
- אפשר להחליף סגנון באמצע הטקסט עם הנחיות בשורה נפרדת: `[[joke]]`, `[[story]]`, `[[calm]]`, `[[dramatic]]`, `[[neutral]]`, `[[base]]`, ואפשר להוסיף שקט עם `[[pause 1.5]]`.
- קול הפניה (אופציונלי): מניחים קובץ wav/mp3/flac של כ-10 שניות בתיקיית `voices/`, והוא יופיע ברשימת הקולות. משתמשים רק בקול שמותר לכם להשתמש בו.

## כמה דברים שכדאי לדעת

- **הפרטיות**: אם הריפו ציבורי, הטקסטים והקבצים ב-branch `results` גלויים לכולם. לתוכן פרטי כדאי ריפו פרטי (ואז Pages דורש תוכנית בתשלום).
- **זמן הרצה**: כל עבודה פותחת קרנל חדש בקאגל ומתקינה את המודל מאפס, אז צפו לכמה דקות לפני שהקול מתחיל להיווצר.
- **ניקוד**: Chatterbox מנקד עברית דרך `dicta-onnx`. אם זה נכשל, ההרצה ממשיכה בלי ניקוד, ובכרטיס התוצאה מופיעה אזהרה.
- **ניקוי**: קרנלים ישנים אפשר למחוק ידנית באתר Kaggle, וקבצים ישנים ב-`results` אפשר למחוק עם git.
- **הערכים של הסגנונות** (`kaggle/worker.py`, `PRESETS`) הם נקודת התחלה. כדאי לכוונן אחרי האזנה.

## מבנה

| נתיב | תפקיד |
| --- | --- |
| `site/index.html` | האתר (קובץ אחד) |
| `.github/workflows/tts.yml` | יצירת קריינות |
| `.github/workflows/pages.yml` | פריסת האתר |
| `scripts/` | הכנת הקרנל, המתנה ל-Kaggle, אריזה ופרסום התוצאה |
| `kaggle/bootstrap.py`, `kaggle/worker.py` | הקוד שרץ בתוך Kaggle |
