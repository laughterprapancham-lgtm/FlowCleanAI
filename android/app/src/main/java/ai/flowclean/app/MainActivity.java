package ai.flowclean.app;

import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.net.Uri;
import android.media.MediaMetadataRetriever;
import android.graphics.Bitmap;
import android.provider.MediaStore;
import android.content.ContentValues;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import java.io.OutputStream;
import java.util.Locale;

public class MainActivity extends Activity {
    private static final int PICK_VIDEO = 41;
    private Uri selectedVideo;
    private MediaMetadataRetriever retriever;
    private LinearLayout root, resultCard;
    private TextView status, fileName, metadata;
    private Button pickButton, frameButton;
    private ImageView framePreview;
    private VideoView videoView;

    private int dp(float v) { return (int)(v * getResources().getDisplayMetrics().density + 0.5f); }
    private GradientDrawableCompat unused;
    private android.graphics.drawable.GradientDrawable bg(int color, int radius) {
        android.graphics.drawable.GradientDrawable d = new android.graphics.drawable.GradientDrawable();
        d.setColor(color); d.setCornerRadius(dp(radius)); return d;
    }
    private TextView text(String s, int size, int color, boolean bold) {
        TextView t = new TextView(this); t.setText(s); t.setTextSize(size); t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return t;
    }
    private Button button(String label) {
        Button b = new Button(this); b.setText(label); b.setAllCaps(false);
        b.setTextColor(Color.WHITE); b.setTextSize(15); b.setBackground(bg(0xFF7257F5, 14));
        b.setPadding(dp(12),dp(8),dp(12),dp(8)); return b;
    }
    private void gap(int h) { View v = new View(this); root.addView(v,new LinearLayout.LayoutParams(1,dp(h))); }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(0xFF10121C); getWindow().setNavigationBarColor(0xFF10121C);
        buildHome();
    }
    private void buildHome() {
        ScrollView scroll = new ScrollView(this); scroll.setFillViewport(true);
        root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20),dp(24),dp(20),dp(28)); root.setBackgroundColor(0xFF10121C);
        scroll.addView(root); setContentView(scroll);
        TextView brand=text("FLOWCLEAN AI",25,0xFFB5A6FF,true); root.addView(brand);
        root.addView(text("FAST • PRIVATE • ON-DEVICE",11,0xFF9AA0B5,true));
        gap(24);
        root.addView(text("Video Inspector",23,Color.WHITE,true));
        root.addView(text("Select a video. Its technical details and preview are processed on this phone — no upload wait.",14,0xFFB8BED0,false));
        gap(18);
        pickButton=button("＋  Choose video"); root.addView(pickButton,new LinearLayout.LayoutParams(-1,dp(54)));
        pickButton.setOnClickListener(v -> pickVideo());
        gap(14);
        status=text("Ready — choose an MP4, MOV or other Android-supported video.",13,0xFF9FA8BE,false);
        root.addView(status);
        gap(16);
        resultCard=new LinearLayout(this); resultCard.setOrientation(LinearLayout.VERTICAL);
        resultCard.setPadding(dp(16),dp(16),dp(16),dp(16)); resultCard.setBackground(bg(0xFF202438,18));
        root.addView(resultCard,new LinearLayout.LayoutParams(-1,-2));
        fileName=text("No video selected",17,Color.WHITE,true); resultCard.addView(fileName);
        metadata=text("Video information will appear here.",13,0xFFD1D5E2,false);
        metadata.setLineSpacing(dp(5),1); resultCard.addView(metadata);
        videoView=new VideoView(this); videoView.setVisibility(View.GONE);
        resultCard.addView(videoView,new LinearLayout.LayoutParams(-1,dp(220)));
        gap(14);
        frameButton=button("Extract preview frame"); frameButton.setEnabled(false);
        root.addView(frameButton,new LinearLayout.LayoutParams(-1,dp(52)));
        frameButton.setOnClickListener(v -> extractFrame());
        framePreview=new ImageView(this); framePreview.setAdjustViewBounds(true); framePreview.setScaleType(ImageView.ScaleType.FIT_CENTER);
        framePreview.setVisibility(View.GONE); root.addView(framePreview,new LinearLayout.LayoutParams(-1,-2));
        gap(18);
        root.addView(text("What this version does",16,Color.WHITE,true));
        root.addView(text("• Local video metadata inspection\n• Video preview\n• Extract and save a still frame\n• No account or cloud upload required",13,0xFFB8BED0,false));
        gap(12);
        root.addView(text("Note: this build does not erase copyright, platform or provenance watermarks. It provides local inspection and frame tools.",11,0xFF8F98AE,false));
    }
    private void pickVideo() {
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT); i.setType("video/*"); i.addCategory(Intent.CATEGORY_OPENABLE);
        startActivityForResult(i,PICK_VIDEO);
    }
    @Override protected void onActivityResult(int requestCode,int resultCode,Intent data) {
        super.onActivityResult(requestCode,resultCode,data);
        if(requestCode==PICK_VIDEO && resultCode==RESULT_OK && data!=null && data.getData()!=null) {
            selectedVideo=data.getData();
            try { getContentResolver().takePersistableUriPermission(selectedVideo,data.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION); } catch(Exception ignored) {}
            inspectVideo();
        }
    }
    private void inspectVideo() {
        if(retriever!=null) try{retriever.release();}catch(Exception ignored){}
        retriever=new MediaMetadataRetriever();
        try {
            retriever.setDataSource(this,selectedVideo);
            String duration=retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
            String width=retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH);
            String height=retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT);
            String rotation=retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION);
            String mime=retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_MIMETYPE);
            long ms=duration==null?0:Long.parseLong(duration);
            String size="Unknown";
            try { android.database.Cursor c=getContentResolver().query(selectedVideo,null,null,null,null); if(c!=null){int ix=c.getColumnIndex(android.provider.OpenableColumns.SIZE);if(c.moveToFirst()&&ix>=0){long n=c.getLong(ix);size=String.format(Locale.US,"%.1f MB",n/1048576.0);} c.close();}}catch(Exception ignored){}
            String title="Selected video"; try { android.database.Cursor c=getContentResolver().query(selectedVideo,null,null,null,null); if(c!=null){int ix=c.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);if(c.moveToFirst()&&ix>=0)title=c.getString(ix);c.close();}}catch(Exception ignored){}
            fileName.setText(title);
            metadata.setText(String.format(Locale.US,"Duration: %d:%02d\nResolution: %s × %s\nRotation: %s°\nFormat: %s\nFile size: %s",ms/60000,(ms/1000)%60,width,height,rotation,mime,size));
            videoView.setVisibility(View.VISIBLE); videoView.setVideoURI(selectedVideo); videoView.setOnPreparedListener(mp -> {mp.setOnVideoSizeChangedListener((m,w,h)->{});}); videoView.start();
            frameButton.setEnabled(true); status.setText("Inspection complete on this device.");
        } catch(Exception e) { status.setText("Could not inspect this video: "+e.getMessage()); frameButton.setEnabled(false); }
    }
    private void extractFrame() {
        if(retriever==null)return;
        Bitmap bitmap=null;
        try {
            bitmap=retriever.getFrameAtTime(-1,MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
            if(bitmap==null)throw new Exception("No frame available");
            framePreview.setImageBitmap(bitmap); framePreview.setVisibility(View.VISIBLE);
            ContentValues values=new ContentValues(); values.put(MediaStore.Images.Media.DISPLAY_NAME,"FlowClean_Frame_"+System.currentTimeMillis()+".jpg");
            values.put(MediaStore.Images.Media.MIME_TYPE,"image/jpeg");
            if(Build.VERSION.SDK_INT>=29) values.put(MediaStore.Images.Media.RELATIVE_PATH,"Pictures/FlowCleanAI");
            Uri out=getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,values);
            if(out==null)throw new Exception("Could not create output file");
            OutputStream stream=getContentResolver().openOutputStream(out);
            if(stream==null)throw new Exception("Could not open output file");
            bitmap.compress(Bitmap.CompressFormat.JPEG,92,stream); stream.close();
            status.setText("Frame saved to Pictures/FlowCleanAI.");
        } catch(Exception e) { status.setText("Frame extraction failed: "+e.getMessage()); }
        finally { if(bitmap!=null)bitmap.recycle(); }
    }
    @Override protected void onDestroy() { if(retriever!=null)try{retriever.release();}catch(Exception ignored){} super.onDestroy(); }
}