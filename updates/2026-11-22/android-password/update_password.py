from pathlib import Path
import sys,shutil,datetime
ANCHOR='column.addView(e,p);return e;'
REPLACE='''// native-password-toggle-v1
if(secret){
    LinearLayout passwordRow=new LinearLayout(this);passwordRow.setGravity(Gravity.CENTER_VERTICAL);
    e.setTransformationMethod(android.text.method.PasswordTransformationMethod.getInstance());
    passwordRow.addView(e,new LinearLayout.LayoutParams(0,-1,1));
    Button toggle=new Button(this);toggle.setText("Show");toggle.setAllCaps(false);toggle.setTextSize(12);toggle.setTextColor(BLUE);toggle.setBackground(round(0xffe8efff));toggle.setContentDescription("Show password");toggle.setMinWidth(0);toggle.setMinimumWidth(0);toggle.setPadding(dp(4),0,dp(4),0);
    passwordRow.addView(toggle,new LinearLayout.LayoutParams(dp(68),-1));
    toggle.setOnClickListener(v->{
        int cursor=e.getSelectionStart();boolean hidden=e.getTransformationMethod() instanceof android.text.method.PasswordTransformationMethod;
        e.setTransformationMethod(hidden?android.text.method.HideReturnsTransformationMethod.getInstance():android.text.method.PasswordTransformationMethod.getInstance());
        toggle.setText(hidden?"Hide":"Show");toggle.setContentDescription(hidden?"Hide password":"Show password");
        e.setSelection(Math.max(0,Math.min(cursor,e.length())));
    });
    column.addView(passwordRow,p);
}else{column.addView(e,p);}
return e;'''
def transform(s):
 if '// native-password-toggle-v1' in s:return s
 if s.count(ANCHOR)!=1:raise RuntimeError('Password field differs from reviewed source. No files changed. Send MainActivity.java.')
 return s.replace(ANCHOR,REPLACE,1)
def install(root):
 p=Path(root)/'app/src/main/java/in/sandssoftware/workforce/MainActivity.java'
 s=p.read_text(encoding='utf-8-sig');u=transform(s)
 if u==s:print('Password toggle already installed. Rebuilding APK.');return
 backup=p.with_name('MainActivity.java.password-backup-'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));shutil.copy2(p,backup)
 try:p.write_text(u,encoding='utf-8')
 except Exception:shutil.copy2(backup,p);raise
 print('PASSWORD SHOW/HIDE APPLIED. Backup: '+str(backup))
if __name__=='__main__':install(sys.argv[1])
