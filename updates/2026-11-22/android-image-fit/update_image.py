from pathlib import Path
import sys,shutil,datetime

def transform(s):
    if '// workforce-image-fit-v1' in s:return s
    old='image.setScaleType(ImageView.ScaleType.CENTER_CROP);'
    height='new LinearLayout.LayoutParams(-1,dp(login?155:115))'
    if s.count(old)!=1 or s.count(height)!=1:
        raise RuntimeError('Banner differs from reviewed design. No files changed. Send MainActivity.java.')
    s=s.replace(old,'image.setScaleType(ImageView.ScaleType.FIT_CENTER);image.setAdjustViewBounds(true); // workforce-image-fit-v1\n',1)
    return s.replace(height,'new LinearLayout.LayoutParams(-1,-2)',1)

def install(root):
    p=Path(root)/'app/src/main/java/in/sandssoftware/workforce/MainActivity.java'
    s=p.read_text(encoding='utf-8-sig');updated=transform(s)
    if updated==s:print('Banner fit fix already applied. Rebuilding.');return
    backup=p.with_name('MainActivity.java.image-backup-'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));shutil.copy2(p,backup)
    try:p.write_text(updated,encoding='utf-8')
    except Exception:shutil.copy2(backup,p);raise
    print('BANNER FIT FIX APPLIED. Backup: '+str(backup))
if __name__=='__main__':install(sys.argv[1])
