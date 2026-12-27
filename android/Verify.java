import com.android.apksig.ApkVerifier;
import java.io.File;
class Verify {
 public static void main(String[] args) throws Exception {
  ApkVerifier.Result result=new ApkVerifier.Builder(new File(args[0])).build().verify();
  if(!result.isVerified())throw new IllegalStateException(result.getErrors().toString());
  System.out.println("APK signature verified · v2 "+result.isVerifiedUsingV2Scheme()+" · v3 "+result.isVerifiedUsingV3Scheme());
 }
}
