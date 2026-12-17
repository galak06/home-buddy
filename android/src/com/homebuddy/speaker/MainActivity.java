package com.homebuddy.speaker;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.widget.TextView;

/** One screen: starts the speaker service and says where it listens. */
public class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, 1);
        }
        startForegroundService(new Intent(this, SpeakerService.class));
        TextView text = new TextView(this);
        text.setTextSize(20);
        text.setPadding(48, 96, 48, 48);
        text.setText("Sara speaker is on (port " + SpeakerService.PORT + ").\n\n"
                + "Sara's voice now plays from this phone. You can close this screen; "
                + "the notification shows it is still running.");
        setContentView(text);
    }
}
