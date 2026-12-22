package tech.skyl3t.songstudy;

import kr.pe.bab2min.Kiwi;

/**
 * Kiwi (Korean words) for Python (lang/ko_java.py): the same engine and model version as the computer's kiwipiepy,
 * from Kiwi's own Android library. A line's pieces cross Chaquopy's bridge as one text, never one by one.
 * Written in Java, not Kotlin, so the same file can be compiled and compared with kiwipiepy on a computer.
 */
public final class KiwiHelp {
    private static Kiwi kiwi;

    private KiwiHelp() {
    }

    /** Opens the model in this folder (once; about a second). */
    public static synchronized void load(String folder) throws Exception {
        if (kiwi == null) {
            kiwi = Kiwi.init(folder);
        }
    }

    /** One piece a line: form, tag number (Kiwi.POSTag; negative: irregular), start and length in UTF-16 units. */
    public static synchronized String tokens(String text) {
        StringBuilder out = new StringBuilder();
        for (Kiwi.Token t : kiwi.tokenize(text, new Kiwi.AnalyzeOption(Kiwi.Match.all))) {
            out.append(t.form).append('\t').append(t.tag).append('\t').append(t.position).append('\t')
                .append(t.length).append('\n');
        }
        return out.toString();
    }
}
