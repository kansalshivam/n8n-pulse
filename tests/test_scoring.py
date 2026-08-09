"""
Tests for the scoring and normalization engine.
"""

from app.scoring import (
    normalize,
    compute_youtube_score,
    compute_forum_score,
    compute_templates_score,
    compute_github_score,
    compute_google_score,
)


class TestNormalize:
    """Tests for the min-max normalization function."""

    def test_normalize_midpoint(self):
        assert normalize(5, 0, 10) == 0.5

    def test_normalize_min_value(self):
        assert normalize(0, 0, 10) == 0.0

    def test_normalize_max_value(self):
        assert normalize(10, 0, 10) == 1.0

    def test_normalize_zero_range(self):
        """When min == max, should return 0.0 (no differentiation possible)."""
        assert normalize(5, 5, 5) == 0.0

    def test_normalize_none_value(self):
        """None input should return 0.0 (missing data)."""
        assert normalize(None, 0, 10) == 0.0

    def test_normalize_clamps_above(self):
        """Values above max should be clamped to 1.0."""
        assert normalize(15, 0, 10) == 1.0

    def test_normalize_clamps_below(self):
        """Values below min should be clamped to 0.0."""
        assert normalize(-5, 0, 10) == 0.0

    def test_normalize_float_values(self):
        result = normalize(0.5, 0.0, 1.0)
        assert abs(result - 0.5) < 1e-10


class TestYouTubeScore:
    """Tests for the YouTube scoring formula: 0.5*views + 0.3*like_ratio + 0.2*comment_ratio."""

    def test_max_views_only(self):
        score = compute_youtube_score(1.0, 0.0, 0.0)
        assert abs(score - 0.5) < 1e-10

    def test_max_engagement_only(self):
        score = compute_youtube_score(0.0, 1.0, 1.0)
        assert abs(score - 0.5) < 1e-10

    def test_all_max(self):
        score = compute_youtube_score(1.0, 1.0, 1.0)
        assert abs(score - 1.0) < 1e-10

    def test_all_zero(self):
        score = compute_youtube_score(0.0, 0.0, 0.0)
        assert score == 0.0

    def test_views_weight_dominant(self):
        """Views should be the most impactful single signal."""
        views_heavy = compute_youtube_score(1.0, 0.0, 0.0)
        like_heavy = compute_youtube_score(0.0, 1.0, 0.0)
        comment_heavy = compute_youtube_score(0.0, 0.0, 1.0)
        assert views_heavy > like_heavy > comment_heavy


class TestForumScore:
    def test_all_max(self):
        score = compute_forum_score(1.0, 1.0, 1.0, 1.0)
        assert abs(score - 1.0) < 1e-10

    def test_all_zero(self):
        assert compute_forum_score(0.0, 0.0, 0.0, 0.0) == 0.0


class TestTemplatesScore:
    def test_max(self):
        assert compute_templates_score(1.0) == 1.0

    def test_zero(self):
        assert compute_templates_score(0.0) == 0.0

    def test_midpoint(self):
        assert abs(compute_templates_score(0.5) - 0.5) < 1e-10


class TestGitHubScore:
    def test_stars_dominant(self):
        """Stars should be weighted more than forks."""
        stars_heavy = compute_github_score(1.0, 0.0)
        forks_heavy = compute_github_score(0.0, 1.0)
        assert stars_heavy > forks_heavy

    def test_all_max(self):
        assert abs(compute_github_score(1.0, 1.0) - 1.0) < 1e-10


class TestGoogleTrendsScore:
    def test_interest_is_weighted_more_than_momentum(self):
        interest_heavy = compute_google_score(1.0, 0.0)
        momentum_heavy = compute_google_score(0.0, 1.0)
        assert interest_heavy > momentum_heavy

    def test_all_max(self):
        assert compute_google_score(1.0, 1.0) == 1.0
