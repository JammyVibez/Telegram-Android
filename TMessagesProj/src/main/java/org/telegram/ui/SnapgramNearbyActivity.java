package org.telegram.ui;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.telegram.messenger.AndroidUtilities;
import org.telegram.snapgram.SnapgramNearbyClient;

import java.util.List;

/**
 * Asks for location, then shows the Snapgram users sharing a position close by.
 *
 * Nothing is sent anywhere until the user grants the permission, and the
 * position is handed to the caller rather than stored on the device, so
 * declining simply means the screen closes.
 */
public class SnapgramNearbyActivity extends Activity implements LocationListener {

    private static final int REQUEST_LOCATION = 7001;

    private TextView status;
    private LinearLayout results;
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(SnapgramUi.BG);
        root.setPadding(dp(24), dp(48), dp(24), dp(24));

        TextView title = SnapgramUi.text(this, "People nearby", 26, SnapgramUi.TEXT);
        title.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        root.addView(title);

        TextView note = SnapgramUi.text(this,
                "Share your location to see Snapgram users around you. Nothing is kept after you leave.",
                14, SnapgramUi.MUTED);
        note.setPadding(0, dp(8), 0, dp(24));
        note.setLineSpacing(dp(4), 1f);
        root.addView(note);

        status = SnapgramUi.text(this, "", 14, SnapgramUi.MUTED);
        status.setPadding(0, dp(16), 0, dp(16));
        root.addView(status);

        results = new LinearLayout(this);
        results.setOrientation(LinearLayout.VERTICAL);
        root.addView(results, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView allow = SnapgramUi.button(this, "Share my location");
        allow.setOnClickListener(v -> requestLocationPermission());
        root.addView(allow, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(root);

        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
            locate();
        } else {
            requestLocationPermission();
        }
    }

    private void requestLocationPermission() {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
            locate();
            return;
        }
        requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION}, REQUEST_LOCATION);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode != REQUEST_LOCATION) {
            return;
        }
        if (grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            locate();
        } else {
            status.setText("Nearby stays off without location. Nothing was shared.");
        }
    }

    private void locate() {
        LocationManager manager = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        if (manager == null) {
            status.setText("This device has no location service.");
            return;
        }
        Location last = null;
        for (String provider : manager.getProviders(true)) {
            Location candidate = manager.getLastKnownLocation(provider);
            if (candidate != null && (last == null || candidate.getTime() > last.getTime())) {
                last = candidate;
            }
        }
        if (last != null) {
            onLocationChanged(last);
            return;
        }
        status.setText("Finding you\u2026");
        try {
            manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, 0, 0, this);
            manager.requestLocationUpdates(LocationManager.NETWORK_PROVIDER, 0, 0, this);
        } catch (SecurityException ignored) {
            status.setText("Location is not allowed.");
        }
    }

    @Override
    public void onLocationChanged(Location location) {
        LocationManager manager = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        if (manager != null) {
            manager.removeUpdates(this);
        }
        status.setText(String.format(java.util.Locale.US, "Sharing from %.4f, %.4f",
                location.getLatitude(), location.getLongitude()));
        SnapgramNearbyClient.lookup(location.getLatitude(), location.getLongitude(),
                (people, error) -> AndroidUtilities.runOnUIThread(() -> {
                    if (error != null) {
                        status.setText("Nearby could not be reached: " + error);
                        results.removeAllViews();
                    } else {
                        show(people);
                    }
                }));
    }

    private void show(List<SnapgramNearbyClient.Person> people) {
        results.removeAllViews();
        if (people.isEmpty()) {
            TextView empty = SnapgramUi.text(this, "Nobody is sharing a position near you yet.", 15, SnapgramUi.MUTED);
            empty.setGravity(Gravity.CENTER);
            results.addView(empty);
            return;
        }
        for (SnapgramNearbyClient.Person person : people) {
            TextView row = SnapgramUi.text(this, person.label(), 16, SnapgramUi.TEXT);
            row.setPadding(dp(16), dp(14), dp(16), dp(14));
            row.setBackground(SnapgramUi.outlined(this, SnapgramUi.SURFACE, 14));
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            params.bottomMargin = dp(10);
            results.addView(row, params);
        }
    }

    @Override
    public void onProviderEnabled(String provider) {
    }

    @Override
    public void onProviderDisabled(String provider) {
    }

    @Override
    public void onStatusChanged(String provider, int status, Bundle extras) {
    }

    private int dp(float value) {
        return SnapgramUi.dp(this, value);
    }
}
