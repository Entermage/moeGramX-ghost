"""Sent-input cleanup of attachment sends, with mutation controls on the production method.

Since the 1838 merge the cleanup is upstream's MessagesController.clearSentFiles/closeSentReply:
only the sent files, the sent text and the sent reply go; what was attached, typed or chosen
meanwhile stays. The real send flow is run by the test_attachment_send harness; no server or
Android UI is simulated.

Retired with the merge: clearSentAttachmentDraft (TDLib draft cleanup by chat/topic/thread) and
the sendOwnsStackLock lock ownership in setIsSendingText; upstream's clearSentFiles and plain
setIsSendingText(boolean) replaced them.
"""
import unittest

import test_attachment_send as send


def source():
    return (send.ROOT / send.SOURCE).read_text()


class AttachmentDraftTest(unittest.TestCase):
    run_source = send.AttachmentSendTest.run_source

    def mutated(self, old, new):
        text = source()
        self.assertEqual(text.count(old), 1, old)
        return text.replace(old, new)

    def test_only_sent_input_is_cleared(self):
        self.run_source(source(), ['typed-meanwhile', 'reply-meanwhile', 'partial', 'network-error'])

    def test_changed_text_protection_negative_control(self):
        broken = self.mutated('if (sentText == null || StringUtils.equalsOrBothEmpty(sentText.text, text)) {', 'if (true) {')
        self.run_source(broken, ['typed-meanwhile'], expected=1)

    def test_files_attached_meanwhile_negative_control(self):
        broken = self.mutated('left.removeAll(sentFiles);', 'left.clear();')
        self.run_source(broken, ['typed-meanwhile'], expected=1)

    def test_reply_chosen_meanwhile_negative_control(self):
        broken = self.mutated('if (replyTo != null && replyTo.equals(getCurrentReplyId())) {', 'if (true) {')
        self.run_source(broken, ['reply-meanwhile'], expected=1)


if __name__ == '__main__': unittest.main()
