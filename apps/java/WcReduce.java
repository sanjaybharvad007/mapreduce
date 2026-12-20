import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;

/** Word count, reduce and combine, in Java. Latin-1 keeps every byte of a key as it was. */
public final class WcReduce {
    public static void main(String[] args) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.ISO_8859_1), 1 << 16);
        PrintStream out = new PrintStream(new java.io.BufferedOutputStream(System.out, 1 << 16), false, StandardCharsets.ISO_8859_1);
        String current = null;
        long total = 0;
        for (String line = in.readLine(); line != null; line = in.readLine()) {
            int tab = line.indexOf('\t');
            String key = tab < 0 ? line : line.substring(0, tab);
            long value = tab < 0 ? 0 : Long.parseLong(line.substring(tab + 1));
            if (!key.equals(current)) {
                if (current != null) {
                    out.print(current + "\t" + total + "\n");
                }
                current = key;
                total = 0;
            }
            total += value;
        }
        if (current != null) {
            out.print(current + "\t" + total + "\n");
        }
        out.flush();
    }
}
