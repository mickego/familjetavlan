package se.navet.familjetavlan;

public class MessagesWidget extends FtWidget {
    String title() {
        return "💬 Meddelanden";
    }

    String defaultKinds() {
        return "messages";
    }

    @Override
    boolean canCompose() {
        return true;
    }
}
