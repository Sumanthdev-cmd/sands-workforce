package in.sandssoftware.workforce;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.View;

/** Decorative vehicles; unrelated to location, attendance or tracking. */
public final class WorkforceRoadView extends View {
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final ValueAnimator animator=ValueAnimator.ofFloat(0f,1f);
    private float phase=0f;
    private boolean paused=false;
    public WorkforceRoadView(Context context){
        super(context);
        setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        animator.setDuration(24000);animator.setRepeatCount(ValueAnimator.INFINITE);
        animator.setInterpolator(new android.view.animation.LinearInterpolator());
        animator.addUpdateListener(a->{phase=(float)a.getAnimatedValue();invalidate();});
    }
    public void toggleMotion(){paused=!paused;sync();}
    public boolean isMotionPaused(){return paused;}
    private void sync(){
        boolean run=isAttachedToWindow()&&getWindowVisibility()==VISIBLE&&isShown()&&!paused&&ValueAnimator.areAnimatorsEnabled();
        if(run){if(!animator.isStarted())animator.start();else if(animator.isPaused())animator.resume();}
        else if(animator.isStarted())animator.pause();
        invalidate();
    }
    @Override protected void onAttachedToWindow(){super.onAttachedToWindow();sync();}
    @Override protected void onDetachedFromWindow(){animator.cancel();super.onDetachedFromWindow();}
    @Override protected void onWindowVisibilityChanged(int visibility){super.onWindowVisibilityChanged(visibility);if(animator!=null)sync();}
    @Override protected void onVisibilityChanged(View changed,int visibility){super.onVisibilityChanged(changed,visibility);if(animator!=null)sync();}
    private void rect(Canvas c,float l,float t,float r,float b,int color){paint.setColor(color);c.drawRoundRect(l,t,r,b,3,3,paint);}
    private void vehicle(Canvas c,float x,float y,boolean van){
        c.save();c.translate(x,y);
        rect(c,1,22,72,36,van?0xff5dd8e8:0xff99afff);
        Path roof=new Path();roof.moveTo(14,23);roof.lineTo(van?14:25,van?5:10);roof.lineTo(49,van?5:10);roof.lineTo(64,23);roof.close();paint.setColor(van?0xff5dd8e8:0xff99afff);c.drawPath(roof,paint);
        rect(c,van?51:28,13,49+12,23,0xff153353);
        rect(c,65,25,72,29,0xffffe9a0);
        for(float wheel:new float[]{17,57}){
            paint.setColor(0xff0c1732);c.drawCircle(wheel,35,8,paint);
            paint.setColor(0xffb7d9ef);c.drawCircle(wheel,35,4,paint);
            c.save();c.rotate(phase*360*24,wheel,35);paint.setColor(0xff203e63);paint.setStrokeWidth(1.5f);c.drawLine(wheel-4,35,wheel+4,35,paint);c.drawLine(wheel,31,wheel,39,paint);c.restore();
        }
        c.restore();
    }
    @Override protected void onDraw(Canvas c){
        super.onDraw(c);float scale=getResources().getDisplayMetrics().density;
        c.save();c.scale(scale,scale);float width=getWidth()/scale,height=getHeight()/scale;
        c.drawColor(0xff101d3e);paint.setColor(0xff405b83);paint.setStrokeWidth(1);
        c.drawLine(0,2,width,2,paint);c.drawLine(0,height-2,width,height-2,paint);
        paint.setColor(0xff7494bf);for(int i=0;i<width;i+=35)c.drawLine(i,height/2,i+15,height/2,paint);
        if(!ValueAnimator.areAnimatorsEnabled()){vehicle(c,width*.2f,0,false);vehicle(c,width*.65f,5,true);}
        else{vehicle(c,phase*(width+170)-85,0,false);vehicle(c,((phase*.8f+.55f)%1f)*(width+170)-85,5,true);}
        c.restore();
    }
}
