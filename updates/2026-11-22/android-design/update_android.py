from pathlib import Path
import shutil,datetime,sys

def transform(s):
 if '// sands-mobile-design-v1' in s:return s
 def once(a,b):
  nonlocal s
  if s.count(a)!=1:raise RuntimeError('Unrecognised Android layout. No files changed: '+a[:65])
  s=s.replace(a,b,1)
 once('    private void render(){','''    // sands-mobile-design-v1
    private void heroArtwork(boolean login){
        LinearLayout hero=new LinearLayout(this);hero.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg=new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff101d45,0xff1267ba});bg.setCornerRadius(dp(20));hero.setBackground(bg);hero.setClipToOutline(true);
        TextView title=text(login?"Your team. Connected.":"Office and field. Together.",23,Color.WHITE);title.setTypeface(Typeface.create("sans-serif",Typeface.BOLD));title.setPadding(dp(18),dp(16),dp(18),dp(8));hero.addView(title);
        ImageView image=new ImageView(this);image.setImageResource(R.drawable.workforce_team);image.setScaleType(ImageView.ScaleType.CENTER_CROP);image.setContentDescription("Office and field teams connected through workforce tools");hero.addView(image,new LinearLayout.LayoutParams(-1,dp(login?155:115)));
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.topMargin=dp(12);p.bottomMargin=dp(14);column.addView(hero,p);
    }
    private void render(){''')
 once('t.setText(value);t.setTextSize(size);','t.setText(value);t.setTypeface(Typeface.create("sans-serif",Typeface.NORMAL));t.setTextSize(size);')
 once('column.addView(header);','column.addView(header);heroArtwork(!renderedLoggedIn);')
 once('TextView brand=text("SandS Workforce",20,BLUE);','TextView brand=text("S  SandS Workforce",20,BLUE);')
 once('column.addView(text("Sign in to your organisation",26,INK));','TextView welcome=text("Welcome back",28,INK);welcome.setTypeface(Typeface.create("sans-serif",Typeface.BOLD));column.addView(welcome);')
 once('group.addView(employee);group.addView(vendor);','employee.setTextColor(INK);vendor.setTextColor(INK);employee.setTypeface(Typeface.create("sans-serif",Typeface.NORMAL));vendor.setTypeface(Typeface.create("sans-serif",Typeface.NORMAL));group.setPadding(dp(8),dp(6),dp(8),dp(6));group.setBackground(round(0xffe8efff));group.addView(employee,new RadioGroup.LayoutParams(0,dp(48),1));group.addView(vendor,new RadioGroup.LayoutParams(0,dp(48),1));')
 once('e.setSingleLine(true);','e.setSingleLine(true);e.setTypeface(Typeface.create("sans-serif",Typeface.NORMAL));e.setContentDescription(label);')
 once('e.setBackground(round(Color.WHITE));','GradientDrawable input=round(Color.WHITE);input.setStroke(dp(1),0xffcedbf0);e.setBackground(input);')
 once('Button b=new Button(this);b.setText(label);','Button b=new Button(this);b.setTypeface(Typeface.create("sans-serif",Typeface.BOLD));b.setText(label);')
 once('card.setBackground(round(Color.WHITE));','card.setBackground(round(Color.WHITE));card.setElevation(dp(2));')
 once('b.setBackground(round(primary?BLUE:0xffe8efff));','GradientDrawable buttonBg=round(primary?BLUE:0xffeef4ff);if(!primary)buttonBg.setStroke(dp(1),0xffcddcf6);b.setBackground(buttonBg);')
 once('workspace=button("Open workspace",()->openWorkspace(false));','workspace=button("Open workspace",()->openWorkspace(false),false);')
 once('"Location is shared with authorised managers during duty. Check out when you finish. Phone alerts and account options are in Settings."','"Location is shared with authorised managers during duty. Check out when you finish. Phone alerts and account options are in Settings."')
 return s

def install(root):
 root=Path(root).resolve();base=root/'app/src/main';java=base/'java/in/sandssoftware/workforce/MainActivity.java';style=base/'res/values/styles.xml';asset=base/'res/drawable/workforce_team.webp'
 source=java.read_text(encoding='utf-8-sig');updated=transform(source)
 if updated==source:print('Mobile design already installed.');return
 styles=style.read_text(encoding="utf-8-sig");newstyles=styles.replace('name="android:fontFamily">sans<','name="android:fontFamily">sans-serif<')
 backup=root/'design-backups'/datetime.datetime.now().strftime('%Y%m%d_%H%M%S');backup.mkdir(parents=True)
 shutil.copy2(java,backup/'MainActivity.java');shutil.copy2(style,backup/'styles.xml')
 if asset.exists():shutil.copy2(asset,backup/asset.name)
 try:
  shutil.copy2(Path(__file__).parent/'android-assets/workforce_team.webp',asset);java.write_text(updated,encoding="utf-8");style.write_text(newstyles,encoding="utf-8")
 except Exception:
  shutil.copy2(backup/'MainActivity.java',java);shutil.copy2(backup/'styles.xml',style)
  if (backup/asset.name).exists():shutil.copy2(backup/asset.name,asset)
  else:asset.unlink(missing_ok=True)
  raise
 print('ANDROID DESIGN APPLIED. Backup: '+str(backup))
if __name__=='__main__':install(sys.argv[1])
