/* Windows host source. No HIP, model, process launch or environment mutation. */
#include "rad_test.h"
#include "brt/ppc_rank_win32.h"

namespace {
namespace rank = brl::brt::ppc_rank;

TEST(ppc_bound_command) {
    const char* argv[] = {"radiance", "--config", "fixture.yaml", "--ppc-rank", "0", "--check"};
    CHECK(rank::command(5, argv));
    CHECK(!rank::command(4, argv));
    CHECK(!rank::command(6, argv));
    argv[4] = "3";
    CHECK(rank::command(5, argv));
    for (auto text : {"", "+0", "-1", " 1", "2 ", "01", "4", "0,1"}) {
        argv[4] = text;
        CHECK(!rank::command(5, argv));
    }
    argv[4] = "1";
    argv[1] = "--ppc-probe";
    CHECK(!rank::command(5, argv));
}

TEST(ppc_bound_decimal) {
    std::uint64_t n = 0;
    REQUIRE(rank::decimal("18446744073709551615", n));
    CHECK(n == UINT64_MAX);
    for (auto bad : {"", "01", "+1", "-1", "1 ", " 1", "0x1", "1,2", "1.0", "18446744073709551616"})
        CHECK(!rank::decimal(bad, n));
    CHECK(n == UINT64_MAX);
    CHECK(rank::decimal("0", n));
    CHECK(n == 0);
    DWORD pid = 0;
    CHECK(!rank::decimal("4294967296", pid));
}

TEST(ppc_bound_guards) {
    brl::brt::ppc_launch::U64 bytes{};
    REQUIRE(rank::gib("6.25", bytes));
    CHECK(bytes.get() == 6400ull * rad::ppc::kMiB);
    for (auto bad : {"", "0", "0.0000000001", "-1", "1.", ".1", "1.2.3", " 6", "nan", "inf",
                     "1e2", "1000001", "7 GiB"})
        CHECK(!rank::gib(bad, bytes));
}

TEST(ppc_bound_missing_evidence) {
    REQUIRE(!rank::active);
    rank::active = std::make_unique<rank::Launch>();
    rank::active->phase = rank::Launch::Phase::Observing;
    CHECK(!rank::check_model(rank::active.get(), -1, 0));
    CHECK(rank::active->rejected.load());
    CHECK(!rank::active->model_read.load());
    CHECK(!rank::active->mapping.ready());
    CHECK(!rank::stage(nullptr));
    CHECK(!rank::active->template_read.load());
    rank::active.reset();
    CHECK(rank::stage(nullptr));
}
}  // namespace

RAD_TEST_MAIN()
