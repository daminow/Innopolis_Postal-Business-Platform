from breaker import CircuitBreaker, CircuitOpen, TrackingUnavailable


def main():
    now = 0
    breaker = CircuitBreaker(clock=lambda: now, minimum=2, pause=3)
    calls = 0

    def read_tracking():
        nonlocal calls
        calls += 1
        print(f"  Вызов отслеживания, цепь {breaker.state}")
        if calls <= 3:
            raise TrackingUnavailable("TRACKING_UNAVAILABLE")
        return "Приём подтверждён"

    for now in (0, 1, 2, 4, 5, 10, 11):
        try:
            outcome = breaker.call(read_tracking)
        except (TrackingUnavailable, CircuitOpen) as error:
            outcome = str(error)
        print(f"t={now}: {outcome}, {breaker.state}, вызовов {calls}")
    assert calls == 5 and breaker.state == "CLOSED"


if __name__ == "__main__":
    main()
