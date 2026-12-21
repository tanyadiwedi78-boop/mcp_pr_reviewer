from repair_agent import chat, session


def made_session(tmp_path):
    """A session with one read, one passing patch and an ending."""
    made = session.start(tmp_path, "proj", "tests/test_calc.py::test_add")
    made.record("model_call", step=1, call={"tool": "read_file", "reason": "add subtracts"})
    made.record("tool_result", step=1, tool="read_file", summary="return a - b")
    made.record("model_call", step=2, call={"tool": "propose_patch", "reason": "this is the cause"})
    made.record("patch", number=1, file="calc.py", function="add", state="PASS", summary="1 passed")
    made.record("finished", status="fixed", reason="the test passes")
    return made


def test_it_answers_about_attempts(tmp_path):
    assert "attempt 1: PASS" in chat.answer(made_session(tmp_path), "what did it try?")


def test_it_answers_about_the_ending(tmp_path):
    assert "the test passes" in chat.answer(made_session(tmp_path), "how did it end?")


def test_it_answers_about_steps(tmp_path):
    assert "2 model steps" in chat.answer(made_session(tmp_path), "how many steps?")


def test_it_answers_about_tools(tmp_path):
    answer = chat.answer(made_session(tmp_path), "which tools?")
    assert "read_file" in answer and "propose_patch" in answer


def test_it_answers_about_the_hypothesis(tmp_path):
    assert "add subtracts" in chat.answer(made_session(tmp_path), "what was the hypothesis?")


def test_an_empty_question_says_how_it_ended(tmp_path):
    assert "the test passes" in chat.answer(made_session(tmp_path), "")


def test_a_session_with_no_ending_says_so(tmp_path):
    made = session.start(tmp_path, "proj", "t")
    assert "interrupted" in chat.answer(made, "how did it end?")


def test_the_chat_loop_answers_until_a_blank_line(tmp_path):
    asked = iter(["what did it try?", "how did it end?", ""])
    said = []
    chat.chat(made_session(tmp_path), reader=lambda prompt: next(asked), writer=said.append)
    assert said[0] == chat.PROMPT
    assert any("attempt 1: PASS" in line for line in said)
    assert any("the test passes" in line for line in said)
