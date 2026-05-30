from sqlmodel import SQLModel, Field  # type: ignore[reportMissingImports]
from datetime import datetime, timezone

"""Data models for ISSB Smart Study application.

This module defines the SQLModel tables and helper data classes used for
users, quiz questions, quiz attempts, feedback, and analyzer records.
"""


class UserBase(SQLModel):
    """Shared base schema for user entities."""
    email: str = Field(unique=True, index=True)
    username: str = Field(unique=True, index=True)
    cnic: int = Field(unique=True, index=True)


class User(UserBase, table=True):
    """Database table for authenticated users."""
    id: int | None = Field(default=None, primary_key=True)
    firstname: str
    lastname: str
    hashed_password: str
    premium_access: bool = Field(default=False)
    premium_activated_at: datetime | None = None


class UserCreate(UserBase):
    """Schema used for creating new users."""
    firstname: str
    lastname: str
    password: str


class UserResponse(UserBase):
    """Schema used for returning user profile data."""
    id: int
    firstname: str
    lastname: str


class UserLogin(SQLModel):
    """Schema used for validating user login requests."""
    email: str
    cnic: int
    password: str


class Token(SQLModel):
    """Response model for access tokens."""
    access_token: str
    token_type: str


class Feedback(SQLModel, table=True):
    """Table for user feedback submissions."""
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    rating: int = Field(index=True)
    comment: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PaymentSubmission(SQLModel, table=True):
    """Manual payment receipt submitted by a user for admin approval."""
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    module_id: str = Field(default="premium_course", index=True)
    module_name: str = Field(default="Premium Course Access")
    amount_pkr: str = Field(default="1200")
    payment_method: str = Field(index=True)
    account_holder: str
    account_number: str
    sender_name: str | None = None
    sender_mobile: str | None = None
    transaction_id: str = Field(index=True)
    receipt_path: str | None = None
    status: str = Field(default="pending", index=True)
    admin_note: str | None = None
    submitted_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    reviewed_at: datetime | None = None


class QuizQuestion(SQLModel, table=True):
    """Question bank model used for all quiz categories."""
    id: int | None = Field(default=None, primary_key=True)
    category: str = Field(index=True)
    image_path: str | None = None

    question: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    correct_option: str
    correct_answer: str


class QuizAttempt(SQLModel, table=True):
    """A logged quiz attempt for a given user identified by CNIC."""
    id: int | None = Field(default=None, primary_key=True)
    cnic: int = Field(index=True)

    # test_id is 1..3 (mapped to categories verbal/nonverbal/academic)
    test_id: int = Field(index=True)
    quiz_category: str = Field(index=True)

    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    submitted_at: datetime | None = None

    duration_seconds: int
    elapsed_seconds: int | None = None

    total_questions: int
    score: int = Field(default=0)
    status: str = Field(default="in_progress")

    # answers stored as JSON-like dict: {"question_id": "A"|"B"|"C"|"D"}
    answers: str | None = None


class AnalyzerData(SQLModel, table=True):
    """Store physical, medical, and academic analyzer data for each user."""
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", unique=True, index=True)

    height: float | None = None  # in inches
    weight: float | None = None  # in kg
    chest: float | None = None   # in inches
    matric_percentage: float | None = None
    fsc_percentage: float | None = None

    # Physical Test Data
    running_time: float | None = None  # in minutes (1.6km)
    pushups: int | None = None
    situps: int | None = None
    chinups: int | None = None

    # Medical Test Data
    eyesight_left: str | None = None
    eyesight_right: str | None = None
    is_color_blind: bool = Field(default=False)
    has_flat_feet: bool = Field(default=False)
    has_knee_knocking: bool = Field(default=False)

    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    preferred_course: str | None = None
    medical_notes: str | None = None

    @property
    def bmi(self) -> float | None:
        """Compute BMI from stored height and weight."""
        if self.weight and self.height:
            height_m = self.height * 0.0254
            return round(self.weight / (height_m ** 2), 1)
        return None

    @property
    def bmi_status(self) -> str:
        """Return a descriptive BMI category."""
        val = self.bmi
        if val is None:
            return "N/A"
        if val < 18.5:
            return "Underweight"
        elif val <= 25:
            return "Normal"
        return "Overweight"

    @property
    def physical_score(self) -> int:
        """Aggregate physical test metrics into a fitness score."""
        score = 0
        if self.running_time is not None:
            if self.running_time <= 8.0:
                score += 30
            elif self.running_time <= 8.5:
                score += 25
            elif self.running_time <= 9.5:
                score += 15
            else:
                score += 5
        if self.pushups is not None:
            if self.pushups >= 20:
                score += 30
            elif self.pushups >= 15:
                score += 20
            elif self.pushups >= 10:
                score += 10
        if self.situps is not None:
            if self.situps >= 25:
                score += 25
            elif self.situps >= 20:
                score += 20
            elif self.situps >= 15:
                score += 10
        if self.chinups is not None:
            if self.chinups >= 5:
                score += 15
            elif self.chinups >= 3:
                score += 10
            elif self.chinups >= 1:
                score += 5
        return min(score, 100)

    @property
    def physical_grade(self) -> str:
        """Return a fitness grade label for the computed physical score."""
        score = self.physical_score
        if score >= 95:
            return "Excellent"
        elif score >= 85:
            return "Strong"
        elif score >= 70:
            return "Good"
        elif score >= 55:
            return "Fair"
        return "Poor"

    @property
    def medical_status(self) -> str:
        """Return a medical clearance status based on medical and vision metrics."""
        if self.height is None or self.weight is None or self.chest is None or not self.eyesight_left or not self.eyesight_right:
            return "Incomplete"
        if self.is_color_blind:
            return "Color Vision Review"
        if self.has_flat_feet or self.has_knee_knocking:
            return "Orthopedic Review"
        if self.eyesight_left != "6/6" or self.eyesight_right != "6/6":
            return "Vision Review"
        if self.bmi is not None and (self.bmi < 18.5 or self.bmi > 25):
            return "Weight Review"
        return "Fit"

    @property
    def academic_status(self) -> str:
        """Return an academic performance status based on stored percentages."""
        if self.matric_percentage is None or self.fsc_percentage is None:
            return "Incomplete"
        if self.matric_percentage >= 80 and self.fsc_percentage >= 80:
            return "Outstanding"
        if self.matric_percentage >= 70 and self.fsc_percentage >= 70:
            return "Strong"
        if self.matric_percentage >= 60 and self.fsc_percentage >= 60:
            return "Satisfactory"
        return "Needs Improvement"

    @property
    def weak_areas(self) -> list[str]:
        """Return a de-duplicated list of weak areas identified from the candidate data."""
        issues: list[str] = []

        if self.running_time is None or self.pushups is None or self.situps is None or self.chinups is None:
            issues.append("Physical Data Missing")
        else:
            if self.running_time > 9.5:
                issues.append("Endurance")
            elif self.running_time > 8.5:
                issues.append("Running Speed")
            if self.pushups < 15:
                issues.append("Upper Body Strength")
            if self.situps < 20:
                issues.append("Core Endurance")
            if self.chinups < 3:
                issues.append("Pull-up Strength")
            if self.physical_score < 85:
                issues.append("Physical Fitness")

        if self.bmi is not None and self.bmi_status != "Normal":
            issues.append("BMI / Weight Management")

        if self.eyesight_left and self.eyesight_left != "6/6":
            issues.append("Vision")
        if self.eyesight_right and self.eyesight_right != "6/6":
            issues.append("Vision")
        if self.is_color_blind:
            issues.append("Color Vision")

        if self.has_flat_feet:
            issues.append("Flat Feet")
        if self.has_knee_knocking:
            issues.append("Knee/Leg Issues")

        if self.matric_percentage is None or self.fsc_percentage is None:
            issues.append("Academic Data Missing")
        elif self.academic_status == "Needs Improvement":
            issues.append("Academic Performance")
        elif self.academic_status == "Satisfactory":
            issues.append("Academic Consistency")

        unique_issues: list[str] = []
        for issue in issues:
            if issue not in unique_issues:
                unique_issues.append(issue)
        return unique_issues

    @property
    def is_complete(self) -> bool:
        """Return True if all core analyzer fields are filled across sections."""
        return (self.medical_status != "Incomplete" and
                self.academic_status != "Incomplete" and
                all(v is not None for v in [self.running_time, self.pushups, self.situps, self.chinups]))

    @property
    def completion_percentage(self) -> int:
        """Calculate the percentage of core analyzer fields currently filled."""
        core_fields = [
            self.height, self.weight, self.chest,
            self.eyesight_left, self.eyesight_right,
            self.matric_percentage, self.fsc_percentage,
            self.running_time, self.pushups, self.situps, self.chinups
        ]
        filled_count = sum(1 for field in core_fields if field is not None and str(field).strip() != "")
        return int((filled_count / len(core_fields)) * 100) if core_fields else 0
