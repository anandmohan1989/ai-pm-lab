from pipeline.understand import join_order_numbers, unfinished_reason


def test_join_spoken_digits():
    assert join_order_numbers("Okay, what about order number 1, 2, 3, 4?") == "Okay, what about order number 1234?"
    assert join_order_numbers("order one two three four") == "order 1234"
    assert join_order_numbers("it's 12 34") == "it's 1234"


def test_leave_real_numbers_alone():
    s = "It was built between 1632 and 1653."
    assert join_order_numbers(s) == s
    assert join_order_numbers("Order 1234 please") == "Order 1234 please"
    assert join_order_numbers("pick 1, 2 or 3") == "pick 1, 2 or 3"          # not 4 digits
    assert join_order_numbers("1, 2, 3, 4, 5") == "1, 2, 3, 4, 5"            # 5 digits: not an order


def test_unfinished_turns():
    assert "partial order number" in unfinished_reason("Can you check order number 1, 2.")
    assert unfinished_reason("I think the problem is.") == "ends with “is”"
    assert unfinished_reason("I think the problem is...") == "trailing off"


def test_finished_turns():
    assert unfinished_reason("Can you check order number 1234?") is None
    assert unfinished_reason("Okay, thank you.") is None
    assert unfinished_reason("What is the weather like?") is None


def test_backchannel_words():
    from pipeline.understand import is_backchannel
    for t in ["Mm-hm.", "Okay, yep.", "Got it.", "Huh, interesting.", "Haan.", "Accha.", "हाँ।", "ठीक है", ""]:
        assert is_backchannel(t), t
    for t in ["Wait, wait.", "Stop.", "No, no, I meant simple interest.", "Okay. Who is the villain?",
              "Sorry, stop.", "Yeah, but what about price?"]:
        assert not is_backchannel(t), t


def test_keep_talking_decision():
    from pipeline.understand import keep_talking
    for t in ["Mm-hm.", "Mom.", "Mammoth.", "Okay, yep.", "Haan.", "Accha.", "हाँ।", "", "Wow."]:
        assert keep_talking(t), t
    for t in ["Wait, wait.", "Stop.", "No, no, I meant simple interest.", "Okay. Who is the villain?",
              "Sorry, stop.", "Yeah, but what about price?", "Ruko ruko", "Bas.", "Hold on",
              "Tell me about the weather in Goa please"]:
        assert not keep_talking(t), t
