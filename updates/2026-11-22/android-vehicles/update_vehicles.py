from pathlib import Path
import shutil,sys,datetime

def transform(s):
 if '// native-moving-vehicles-v1' in s:return s
 anchor='LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.topMargin=dp(12);p.bottomMargin=dp(14);column.addView(hero,p);'
 if s.count(anchor)!=1:raise RuntimeError('Banner differs from reviewed design. No files changed; send MainActivity.java.')
 addition='''// native-moving-vehicles-v1
        WorkforceRoadView road=new WorkforceRoadView(this);hero.addView(road,new LinearLayout.LayoutParams(-1,dp(52)));
        Button motion=new Button(this);motion.setText("Pause motion");motion.setAllCaps(false);motion.setTextSize(11);motion.setTypeface(Typeface.create("sans-serif",Typeface.NORMAL));motion.setTextColor(Color.WHITE);motion.setBackgroundColor(Color.TRANSPARENT);motion.setMinHeight(dp(48));motion.setContentDescription("Pause decorative vehicle animation");
        motion.setOnClickListener(v->{road.toggleMotion();motion.setText(road.isMotionPaused()?"Play motion":"Pause motion");motion.setContentDescription(road.isMotionPaused()?"Play decorative vehicle animation":"Pause decorative vehicle animation");});hero.addView(motion,new LinearLayout.LayoutParams(-1,dp(48)));
        '''
 s=s.replace(anchor,addition+anchor,1)
 # Also retain the full illustration instead of cropping if the fit fix was not applied.
 s=s.replace('image.setScaleType(ImageView.ScaleType.CENTER_CROP);','image.setScaleType(ImageView.ScaleType.FIT_CENTER);image.setAdjustViewBounds(true);')
 return s.replace('new LinearLayout.LayoutParams(-1,dp(login?155:115))','new LinearLayout.LayoutParams(-1,-2)')
def install(root):
 folder=Path(root)/'app/src/main/java/in/sandssoftware/workforce';main=folder/'MainActivity.java';view=folder/'WorkforceRoadView.java';payload=Path(__file__).with_name(view.name)
 source=main.read_text(encoding='utf-8-sig');updated=transform(source)
 if view.exists() and view.read_bytes()!=payload.read_bytes():raise RuntimeError('Vehicle view already differs. No files changed.')
 backup=Path(root)/'design-backups'/('Vehicles_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));backup.mkdir(parents=True);shutil.copy2(main,backup/main.name)
 existed=view.exists()
 if existed:shutil.copy2(view,backup/view.name)
 try:shutil.copy2(payload,view);main.write_text(updated,encoding='utf-8')
 except Exception:
  shutil.copy2(backup/main.name,main)
  if existed:shutil.copy2(backup/view.name,view)
  else:view.unlink(missing_ok=True)
  raise
 print('NATIVE VEHICLES ADDED. Backup: '+str(backup))
if __name__=='__main__':install(sys.argv[1])
