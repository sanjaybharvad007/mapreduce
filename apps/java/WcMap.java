import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/** Word count, map, in Java. A word is a run of ASCII letters and digits, lower-cased. */
public final class WcMap {
    public static void main(String[] args) throws IOException {
        InputStream in = new BufferedInputStream(System.in, 1 << 16);
        OutputStream out = new BufferedOutputStream(System.out, 1 << 16);
        ByteArrayOutputStream word = new ByteArrayOutputStream();
        byte[] tail = {'\t', '1', '\n'};
        int c;
        while (true) {
            c = in.read();
            if (c >= 'A' && c <= 'Z') {
                word.write(c + 32);
            } else if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) {
                word.write(c);
            } else {
                if (word.size() > 0) {
                    word.writeTo(out);
                    out.write(tail);
                    word.reset();
                }
                if (c < 0) {
                    break;
                }
            }
        }
        out.flush();
    }
}
