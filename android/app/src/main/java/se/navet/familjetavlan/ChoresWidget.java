package se.navet.familjetavlan;

public class ChoresWidget extends FtWidget {
    String title() {
        return "✅ Sysslor";
    }

    @Override
    boolean canNav() {
        return true;
    }

    String defaultKinds() {
        return "chores";
    }
}
