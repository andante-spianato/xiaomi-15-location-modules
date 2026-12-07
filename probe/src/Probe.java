package local.dada.fusedcheck;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.location.*;
import android.util.Log;
import android.view.WindowManager;
import android.widget.TextView;
import java.util.Locale;

public final class Probe extends Activity implements LocationListener {
    private LocationManager manager;
    private long start;
    private int fresh, old;
    private final Handler handler = new Handler(android.os.Looper.getMainLooper());
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        setShowWhenLocked(true);
        setTurnScreenOn(true);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        TextView label = new TextView(this);
        label.setText("正在测试 Android 融合定位，约一分钟后自动结束。");
        setContentView(label);
        manager = getSystemService(LocationManager.class);
        start = SystemClock.elapsedRealtimeNanos();
        Log.i("DadaFusionCheck","BEGIN "+getIntent().getStringExtra("trial")+" t="+start);
        LocationRequest request = new LocationRequest.Builder(1000L)
                .setQuality(LocationRequest.QUALITY_BALANCED_POWER_ACCURACY).setDurationMillis(55000).build();
        manager.requestLocationUpdates(LocationManager.FUSED_PROVIDER,request,getMainExecutor(),this);
        handler.postDelayed(() -> {Log.i("DadaFusionCheck","END fresh="+fresh+" older="+old); finish();},55000);
    }
    @Override public void onLocationChanged(Location l) {
        long now=SystemClock.elapsedRealtimeNanos();
        boolean current=l.getElapsedRealtimeNanos()>=start;
        if(current) fresh++; else old++;
        Log.i("DadaFusionCheck",String.format(Locale.ROOT,"fix fresh=%s source=%s mock=%s delayMs=%d ageMs=%d accM=%.1f",current,l.getProvider(),l.isMock(),(now-start)/1000000,(now-l.getElapsedRealtimeNanos())/1000000,l.getAccuracy()));
    }
    @Override protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        manager.removeUpdates(this);
        super.onDestroy();
    }
}
