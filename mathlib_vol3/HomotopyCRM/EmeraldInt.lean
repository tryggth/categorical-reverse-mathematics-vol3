/-
Zero-axiom pure Lean 4 `Init` arithmetic, Grothendieck-pair `Int` ring,
divisibility, `Int.pow` `natAbs`, finite choice, and subset pigeonhole helpers.
Lives in namespace `EmeraldInt` so `AuditEnv` audits axioms transitively.
-/
namespace EmeraldInt

abbrev fz {n : Nat} : Fin (n + 1) := ⟨0, Nat.zero_lt_succ n⟩
abbrev f1 {n : Nat} : Fin (n + 2) := ⟨1, Nat.succ_lt_succ (Nat.zero_lt_succ n)⟩
abbrev fsucc {n : Nat} (i : Fin n) : Fin (n + 1) := ⟨i.val + 1, Nat.succ_lt_succ i.isLt⟩
theorem add_congr {a b c d : Nat} (h1 : a = b) (h2 : c = d) : a + c = b + d := h1 ▸ h2 ▸ rfl
theorem n_add_assoc : ∀ a b c : Nat, a + b + c = a + (b + c)
  | _, _, 0 => rfl | a, b, c + 1 => congrArg Nat.succ (n_add_assoc a b c)
theorem n_add_lc (a b c : Nat) : a + (b + c) = b + (a + c) :=
  (n_add_assoc a b c).symm.trans ((congrArg (· + c) (Nat.add_comm a b)).trans (n_add_assoc b a c))
theorem n_swap4 (a b c d : Nat) : (a + b) + (c + d) = (a + c) + (b + d) :=
  (n_add_assoc a b (c + d)).trans ((congrArg (a + ·) (n_add_lc b c d)).trans (n_add_assoc a c (b + d)).symm)
theorem n_p_id1 (A B C D : Nat) : D + ((A + C) + (A + B)) = (A + (B + (C + D))) + A := by
  rw [n_add_assoc A C (A + B), n_add_lc C A B, n_add_lc D A, n_add_lc D A,
      Nat.add_comm D (C + B), Nat.add_comm C B, n_add_assoc B C D, Nat.add_comm (A + (B + (C + D))) A]
theorem n_p_id2 (A B C D : Nat) : D + ((A + B) + (C + A)) = A + (A + (B + (C + D))) := by
  rw [Nat.add_comm C A, n_add_assoc A B (A + C), n_add_lc B A C, n_add_lc D A, n_add_lc D A,
      Nat.add_comm D (B + C), n_add_assoc B C D]
theorem n_add_mul : ∀ a b c : Nat, (a + b) * c = a * c + b * c
  | _, _, 0 => rfl | a, b, c + 1 => (congrArg (· + (a + b)) (n_add_mul a b c)).trans (n_swap4 (a * c) (b * c) a b)
theorem n_mul_assoc : ∀ a b c : Nat, a * b * c = a * (b * c)
  | _, _, 0 => rfl | a, b, c + 1 => (congrArg (· + a * b) (n_mul_assoc a b c)).trans (Nat.mul_add a (b * c) b).symm
theorem n_mul_ab (a b c d : Nat) : (a + b) * (c + d) = a * c + (a * d + (b * c + b * d)) := by
  rw [n_add_mul, Nat.mul_add, Nat.mul_add, n_add_assoc]
theorem n_two_mul (n : Nat) : 2 * n = n + n := by
  rw [Nat.mul_comm 2 n]; change n * 1 + n = n + n; rw [Nat.mul_one]
theorem n_add_sub_cancel : ∀ {a b : Nat}, a ≤ b → a + (b - a) = b
  | 0, b, _ => Nat.zero_add b
  | a + 1, b + 1, h => by rw [Nat.succ_sub_succ, Nat.succ_add]; exact congrArg Nat.succ (n_add_sub_cancel (Nat.le_of_succ_le_succ h))
  | _ + 1, 0, h => False.elim (Nat.not_lt_zero _ (Nat.lt_of_succ_le h))
theorem n_sub_le : ∀ a b : Nat, a - b ≤ a
  | a, 0 => Nat.le_refl a | 0, _ + 1 => by rw [Nat.zero_sub]; exact Nat.zero_le 0
  | a + 1, b + 1 => by rw [Nat.succ_sub_succ]; exact Nat.le_trans (n_sub_le a b) (Nat.le_succ a)
theorem n_sub_zero_of_le : ∀ {a b : Nat}, a ≤ b → a - b = 0
  | 0, _, _ => Nat.zero_sub _ | _ + 1, 0, h => False.elim (Nat.not_lt_zero _ (Nat.lt_of_succ_le h))
  | a + 1, b + 1, h => by rw [Nat.succ_sub_succ]; exact n_sub_zero_of_le (Nat.le_of_succ_le_succ h)
theorem n_pow_add (m : Nat) : ∀ a b : Nat, m ^ (a + b) = m ^ a * m ^ b
  | _, 0 => (Nat.mul_one _).symm | a, b + 1 => (congrArg (· * m) (n_pow_add m a b)).trans (n_mul_assoc _ _ _)
theorem n_pow_mul (m a : Nat) : ∀ b : Nat, (m ^ a) ^ b = m ^ (a * b)
  | 0 => rfl | b + 1 => (congrArg (· * m ^ a) (n_pow_mul m a b)).trans (n_pow_add m (a * b) a).symm
theorem n_trich : ∀ x y : Nat, (∃ d, x = y + d) ∨ (∃ d, y = x + d + 1)
  | 0, 0 => Or.inl ⟨0, rfl⟩ | 0, y + 1 => Or.inr ⟨y, (Nat.zero_add _).symm⟩
  | x + 1, 0 => Or.inl ⟨x + 1, (Nat.zero_add _).symm⟩
  | x + 1, y + 1 => match n_trich x y with
    | Or.inl ⟨d, h⟩ => Or.inl ⟨d, by rw [h, Nat.succ_add]⟩
    | Or.inr ⟨d, h⟩ => Or.inr ⟨d, by rw [h, Nat.succ_add, Nat.succ_add]⟩
theorem n_eq_of_add_r : ∀ {a b c : Nat}, a + c = b + c → a = b
  | _, _, 0, h => h | _, _, _ + 1, h => n_eq_of_add_r (Nat.succ.inj h)
theorem n_lt_of_add_lt_add_r : ∀ {a b c : Nat}, a + c < b + c → a < b
  | _, _, 0, h => h | _, _, _ + 1, h => n_lt_of_add_lt_add_r (Nat.lt_of_succ_lt_succ h)
theorem n_lt_or_eq_or_gt (x y : Nat) : x < y ∨ x = y ∨ y < x :=
  match n_trich x y with
  | Or.inl ⟨0, h⟩ => Or.inr (Or.inl h)
  | Or.inl ⟨d + 1, h⟩ => Or.inr (Or.inr (h ▸ Nat.lt_of_succ_le (Nat.add_le_add_left (Nat.succ_le_succ (Nat.zero_le d)) y)))
  | Or.inr ⟨d, h⟩ => Or.inl (h ▸ Nat.lt_of_succ_le (Nat.add_le_add_left (Nat.succ_le_succ (Nat.zero_le d)) x))
theorem n_sub_succ_eq {r m : Nat} (h : m + 1 ≤ r) : r - m = r - (m + 1) + 1 :=
  n_eq_of_add_r (c := m) (by
    rw [Nat.add_comm (r - m) m, n_add_sub_cancel (Nat.le_trans (Nat.le_succ m) h),
        n_add_assoc (r - (m + 1)) 1 m, Nat.add_comm 1 m, Nat.add_comm (r - (m + 1)) (m + 1), n_add_sub_cancel h])
theorem n_beq_eq : ∀ {a b : Nat}, Nat.beq a b = true → a = b
  | 0, 0, _ => rfl | 0, _ + 1, h | _ + 1, 0, h => False.elim (Bool.noConfusion h)
  | _ + 1, _ + 1, h => congrArg Nat.succ (n_beq_eq h)
theorem n_beq_self : ∀ a : Nat, Nat.beq a a = true | 0 => rfl | a + 1 => n_beq_self a
theorem sNN_add_k : ∀ a b k : Nat, Int.subNatNat (a + k) (b + k) = Int.subNatNat a b
  | _, _, 0 => rfl | a, b, k + 1 => by
    change Int.subNatNat ((a + k) + 1) ((b + k) + 1) = Int.subNatNat a b
    dsimp only [Int.subNatNat]; rw [Nat.succ_sub_succ, Nat.succ_sub_succ]; exact sNN_add_k a b k
theorem sNN_eq {a₁ b₁ a₂ b₂ : Nat} (h : a₁ + b₂ = a₂ + b₁) : Int.subNatNat a₁ b₁ = Int.subNatNat a₂ b₂ := by
  have h1 := (sNN_add_k a₁ b₁ b₂).symm; rw [h, Nat.add_comm b₁ b₂] at h1; exact h1.trans (sNN_add_k a₂ b₂ b₁)
theorem sNN_ofNat (a : Nat) : Int.subNatNat a 0 = Int.ofNat a := by dsimp only [Int.subNatNat]; rw [Nat.zero_sub, Nat.sub_zero]
theorem sNN_of_add_r (a b : Nat) : Int.subNatNat (b + a) b = Int.ofNat a := by
  rw [Nat.add_comm b a]; have h := sNN_add_k a 0 b; rw [Nat.zero_add] at h; exact h.trans (sNN_ofNat a)
theorem sNN_neg_add (a b : Nat) : Int.subNatNat a (a + b + 1) = Int.negSucc b := by
  have h := sNN_add_k 0 (b + 1) a; rw [Nat.zero_add, Nat.add_comm (b + 1) a, ← n_add_assoc] at h; exact h
theorem z_negOfNat : ∀ n : Nat, Int.negOfNat n = Int.subNatNat 0 n | 0 => rfl | _ + 1 => rfl
theorem z_neg_ofNat : ∀ n : Nat, -Int.ofNat n = Int.subNatNat 0 n | 0 => rfl | _ + 1 => rfl
theorem z_neg_neg : ∀ x : Int, -(-x) = x | .ofNat 0 => rfl | .ofNat (_ + 1) => rfl | .negSucc _ => rfl
def zPos : Int → Nat | .ofNat a => a | .negSucc _ => 0
def zNeg : Int → Nat | .ofNat _ => 0 | .negSucc b => b + 1
theorem z_to_pair : ∀ x : Int, x = Int.subNatNat (zPos x) (zNeg x) | .ofNat a => (sNN_ofNat a).symm | .negSucc _ => rfl
theorem z_neg_pair (a b : Nat) : -Int.subNatNat a b = Int.subNatNat b a :=
  match n_trich a b with
  | Or.inl ⟨d, h⟩ => by subst h; rw [sNN_of_add_r, z_neg_ofNat]; exact sNN_eq (by rw [Nat.zero_add, Nat.add_comm])
  | Or.inr ⟨d, h⟩ => by subst h; rw [sNN_neg_add]; change Int.ofNat (d + 1) = Int.subNatNat (a + d + 1) a; rw [n_add_assoc, sNN_of_add_r]
theorem z_add_pair (a₁ b₁ a₂ b₂ : Nat) :
    Int.subNatNat a₁ b₁ + Int.subNatNat a₂ b₂ = Int.subNatNat (a₁ + a₂) (b₁ + b₂) :=
  match n_trich a₁ b₁, n_trich a₂ b₂ with
  | Or.inl ⟨d₁, h₁⟩, Or.inl ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_of_add_r, sNN_of_add_r]; change Int.ofNat (d₁ + d₂) = _; rw [← sNN_ofNat (d₁ + d₂)]
    exact sNN_eq (by rw [Nat.add_zero, n_swap4 b₁ d₁ b₂ d₂, Nat.add_comm])
  | Or.inl ⟨d₁, h₁⟩, Or.inr ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_of_add_r, sNN_neg_add]; change Int.subNatNat d₁ (d₂ + 1) = _
    exact sNN_eq (by
      rw [n_add_assoc a₂ d₂ 1, n_add_assoc b₁ d₁ a₂, n_add_lc d₁ b₁ (a₂ + (d₂ + 1)),
          ← n_add_assoc d₁ a₂ (d₂ + 1), ← n_add_assoc b₁ (d₁ + a₂) (d₂ + 1)])
  | Or.inr ⟨d₁, h₁⟩, Or.inl ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_neg_add, sNN_of_add_r]; change Int.subNatNat d₂ (d₁ + 1) = _
    exact sNN_eq (by
      rw [n_add_assoc a₁ d₁ 1, n_add_assoc a₁ (d₁ + 1) b₂, n_add_lc d₂ a₁,
          Nat.add_comm (d₁ + 1) b₂, n_add_lc d₂ b₂,
          n_add_assoc a₁ (b₂ + d₂) (d₁ + 1), n_add_assoc b₂ d₂ (d₁ + 1)])
  | Or.inr ⟨d₁, h₁⟩, Or.inr ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_neg_add, sNN_neg_add]; change Int.subNatNat 0 (d₁ + d₂ + 2) = _
    exact sNN_eq (by
      rw [Nat.zero_add, n_add_assoc a₁ d₁ 1, n_add_assoc a₂ d₂ 1, n_swap4 a₁ (d₁ + 1) a₂ (d₂ + 1),
          show d₁ + 1 + (d₂ + 1) = d₁ + d₂ + 2 from by rw [n_add_assoc d₁ 1 (d₂ + 1), Nat.add_comm 1 (d₂ + 1), ← n_add_assoc d₁ d₂ 2]])
theorem z_mul_pair (a₁ b₁ a₂ b₂ : Nat) :
    Int.subNatNat a₁ b₁ * Int.subNatNat a₂ b₂ = Int.subNatNat (a₁ * a₂ + b₁ * b₂) (a₁ * b₂ + b₁ * a₂) :=
  match n_trich a₁ b₁, n_trich a₂ b₂ with
  | Or.inl ⟨d₁, h₁⟩, Or.inl ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_of_add_r, sNN_of_add_r]; change Int.ofNat (d₁ * d₂) = _; rw [← sNN_ofNat (d₁ * d₂)]
    exact sNN_eq (by
      rw [Nat.add_zero, n_mul_ab b₁ d₁ b₂ d₂, n_add_mul b₁ d₁ b₂, Nat.mul_add b₁ b₂ d₂]
      exact n_p_id1 (b₁ * b₂) (b₁ * d₂) (d₁ * b₂) (d₁ * d₂))
  | Or.inl ⟨d₁, h₁⟩, Or.inr ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_of_add_r, sNN_neg_add]; change Int.negOfNat (d₁ * (d₂ + 1)) = _; rw [z_negOfNat]
    exact sNN_eq (by
      rw [Nat.zero_add, n_add_assoc a₂ d₂ 1, n_mul_ab b₁ d₁ a₂ (d₂ + 1), n_add_mul b₁ d₁ a₂, Nat.mul_add b₁ a₂ (d₂ + 1),
          Nat.add_comm (b₁ * a₂ + d₁ * a₂ + (b₁ * a₂ + b₁ * (d₂ + 1))) (d₁ * (d₂ + 1))]
      exact (n_p_id1 (b₁ * a₂) (b₁ * (d₂ + 1)) (d₁ * a₂) (d₁ * (d₂ + 1))).symm)
  | Or.inr ⟨d₁, h₁⟩, Or.inl ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_neg_add, sNN_of_add_r]; change Int.negOfNat ((d₁ + 1) * d₂) = _; rw [z_negOfNat]
    exact sNN_eq (by
      rw [Nat.zero_add, n_add_assoc a₁ d₁ 1, n_mul_ab a₁ (d₁ + 1) b₂ d₂, Nat.mul_add a₁ b₂ d₂, n_add_mul a₁ (d₁ + 1) b₂,
          Nat.add_comm (a₁ * b₂) ((d₁ + 1) * b₂), Nat.add_comm (a₁ * b₂ + a₁ * d₂ + ((d₁ + 1) * b₂ + a₁ * b₂)) ((d₁ + 1) * d₂)]
      exact (n_p_id2 (a₁ * b₂) (a₁ * d₂) ((d₁ + 1) * b₂) ((d₁ + 1) * d₂)).symm)
  | Or.inr ⟨d₁, h₁⟩, Or.inr ⟨d₂, h₂⟩ => by
    subst h₁ h₂; rw [sNN_neg_add, sNN_neg_add]; change Int.ofNat ((d₁ + 1) * (d₂ + 1)) = _; rw [← sNN_ofNat]
    exact sNN_eq (by
      rw [Nat.add_zero, n_add_assoc a₁ d₁ 1, n_add_assoc a₂ d₂ 1, n_mul_ab a₁ (d₁ + 1) a₂ (d₂ + 1),
          Nat.mul_add a₁ a₂ (d₂ + 1), n_add_mul a₁ (d₁ + 1) a₂, Nat.add_comm (a₁ * a₂) ((d₁ + 1) * a₂)]
      exact n_p_id2 (a₁ * a₂) (a₁ * (d₂ + 1)) ((d₁ + 1) * a₂) ((d₁ + 1) * (d₂ + 1)))
theorem z_add_comm (a b : Int) : a + b = b + a := by
  rw [z_to_pair a, z_to_pair b, z_add_pair, z_add_pair]; exact sNN_eq (by rw [Nat.add_comm (zPos a), Nat.add_comm (zNeg b)])
theorem z_add_assoc (a b c : Int) : a + b + c = a + (b + c) := by
  rw [z_to_pair a, z_to_pair b, z_to_pair c, z_add_pair, z_add_pair, z_add_pair, z_add_pair]
  exact sNN_eq (by rw [n_add_assoc (zPos a), n_add_assoc (zNeg a)])
theorem z_zero_add (a : Int) : 0 + a = a := by
  rw [z_to_pair a]; change Int.subNatNat 0 0 + _ = _; rw [z_add_pair, Nat.zero_add, Nat.zero_add]
theorem z_add_neg (a : Int) : a + -a = 0 := by
  rw [z_to_pair a, z_neg_pair, z_add_pair]; change Int.subNatNat _ _ = Int.subNatNat 0 0
  exact sNN_eq (by rw [Nat.zero_add, Nat.add_zero, Nat.add_comm])
theorem z_mul_comm (a b : Int) : a * b = b * a := by
  rw [z_to_pair a, z_to_pair b, z_mul_pair, z_mul_pair]
  exact sNN_eq (by rw [Nat.mul_comm (zPos a), Nat.mul_comm (zNeg a), Nat.mul_comm (zPos a), Nat.mul_comm (zNeg a), Nat.add_comm (zNeg b * zPos a)])
theorem z_mul_assoc (a b c : Int) : a * b * c = a * (b * c) := by
  rw [z_to_pair a, z_to_pair b, z_to_pair c, z_mul_pair, z_mul_pair, z_mul_pair, z_mul_pair]
  exact sNN_eq (by
    rw [n_add_mul, n_add_mul, n_add_mul, n_add_mul, Nat.mul_add, Nat.mul_add, Nat.mul_add, Nat.mul_add,
        n_mul_assoc, n_mul_assoc, n_mul_assoc, n_mul_assoc, n_mul_assoc, n_mul_assoc, n_mul_assoc, n_mul_assoc]
    exact add_congr ((n_swap4 _ _ _ _).trans (congrArg (_ + ·) (Nat.add_comm _ _)))
      ((congrArg (_ + ·) (Nat.add_comm _ _)).trans (n_swap4 _ _ _ _)))
theorem z_mul_left_comm (a b c : Int) : a * (b * c) = b * (a * c) :=
  (z_mul_assoc a b c).symm.trans ((congrArg (· * c) (z_mul_comm a b)).trans (z_mul_assoc b a c))
theorem z_mul_add (a b c : Int) : a * (b + c) = a * b + a * c := by
  rw [z_to_pair a, z_to_pair b, z_to_pair c, z_add_pair, z_mul_pair, z_mul_pair, z_mul_pair, z_add_pair]
  exact sNN_eq (by rw [Nat.mul_add, Nat.mul_add, Nat.mul_add, Nat.mul_add]; exact add_congr (n_swap4 _ _ _ _) (n_swap4 _ _ _ _))
theorem z_add_mul (a b c : Int) : (a + b) * c = a * c + b * c :=
  (z_mul_comm _ _).trans ((z_mul_add c a b).trans (by rw [z_mul_comm c a, z_mul_comm c b]))
theorem z_neg_mul (a b : Int) : (-a) * b = -(a * b) := by
  rw [z_to_pair a, z_to_pair b, z_neg_pair, z_mul_pair, z_mul_pair, z_neg_pair]
  exact sNN_eq (by rw [Nat.add_comm (zNeg a * zPos b), Nat.add_comm (zNeg a * zNeg b)])
theorem z_mul_neg (a b : Int) : a * (-b) = -(a * b) :=
  (z_mul_comm _ _).trans ((z_neg_mul b a).trans (congrArg Neg.neg (z_mul_comm b a)))
theorem z_zero_mul (a : Int) : 0 * a = 0 := (z_mul_comm 0 a).trans (Int.mul_zero a)
theorem z_one_mul : ∀ a : Int, 1 * a = a
  | .ofNat n => congrArg Int.ofNat (Nat.one_mul n)
  | .negSucc n => by change Int.negOfNat (1 * (n + 1)) = Int.negSucc n; rw [Nat.one_mul]; rfl
theorem z_mul_one (a : Int) : a * 1 = a := (z_mul_comm a 1).trans (z_one_mul a)
theorem z_eq_zero_of_neg : ∀ {x : Int}, x = -x → x = 0
  | .ofNat 0, _ => rfl | .ofNat (_ + 1), h => by cases h | .negSucc _, h => by cases h
theorem z_swap4 (a b c d : Int) : (a + b) + (c + d) = (a + c) + (b + d) :=
  (z_add_assoc a b (c + d)).trans
    ((congrArg (a + ·) ((z_add_assoc b c d).symm.trans ((congrArg (· + d) (z_add_comm b c)).trans (z_add_assoc c b d)))).trans
      (z_add_assoc a c (b + d)).symm)
theorem z_dvd_add {m a b : Int} (h1 : m ∣ a) (h2 : m ∣ b) : m ∣ a + b :=
  let ⟨x, hx⟩ := h1; let ⟨y, hy⟩ := h2; ⟨x + y, by rw [hx, hy, z_mul_add]⟩
theorem z_dvd_trans {a b c : Int} (h1 : a ∣ b) (h2 : b ∣ c) : a ∣ c :=
  let ⟨x, hx⟩ := h1; let ⟨y, hy⟩ := h2; ⟨x * y, by rw [hy, hx, z_mul_assoc]⟩
theorem z_dvd_mul_r {a b c : Int} (h : a ∣ c) : a ∣ b * c :=
  let ⟨k, hk⟩ := h; ⟨b * k, by rw [hk, z_mul_left_comm]⟩
theorem z_mul_dvd_mul {a b c d : Int} (h1 : a ∣ c) (h2 : b ∣ d) : a * b ∣ c * d :=
  let ⟨x, hx⟩ := h1; let ⟨y, hy⟩ := h2; ⟨x * y, by rw [hx, hy, z_mul_assoc, z_mul_left_comm x, ← z_mul_assoc]⟩
theorem z_natAbs_neg : ∀ x : Int, (-x).natAbs = x.natAbs | .ofNat 0 => rfl | .ofNat (_ + 1) => rfl | .negSucc _ => rfl
theorem z_natAbs_negOfNat : ∀ n : Nat, (Int.negOfNat n).natAbs = n | 0 => rfl | _ + 1 => rfl
theorem z_natAbs_mul : ∀ a b : Int, (a * b).natAbs = a.natAbs * b.natAbs
  | .ofNat _, .ofNat _ => rfl | .ofNat m, .negSucc n => z_natAbs_negOfNat (m * (n + 1))
  | .negSucc m, .ofNat n => z_natAbs_negOfNat ((m + 1) * n) | .negSucc _, .negSucc _ => rfl
theorem z_eq_zero_of_natAbs : ∀ {x : Int}, x.natAbs = 0 → x = 0
  | .ofNat 0, _ => rfl | .ofNat (_ + 1), h => Nat.noConfusion h | .negSucc _, h => Nat.noConfusion h
theorem z_mul_eq_zero {a b : Int} (h : a * b = 0) : a = 0 ∨ b = 0 := by
  have hm : a.natAbs * b.natAbs = 0 := (z_natAbs_mul a b).symm.trans (congrArg Int.natAbs h)
  match ha : a.natAbs, hb : b.natAbs with
  | 0, _ => exact Or.inl (z_eq_zero_of_natAbs ha) | _, 0 => exact Or.inr (z_eq_zero_of_natAbs hb)
  | _ + 1, _ + 1 => rw [ha, hb] at hm; exact False.elim (Nat.noConfusion hm)
theorem z_dvd_of_natAbs : ∀ {a b : Int}, Int.ofNat a.natAbs ∣ b → a ∣ b
  | .ofNat _, _, h => h
  | .negSucc a, _, ⟨q, hq⟩ =>
    ⟨-q, by rw [z_mul_neg]; exact hq.trans (by rw [← z_neg_mul]; rfl)⟩
theorem z_natAbs_dvd_of_dvd : ∀ {a b : Int}, a ∣ b → Int.ofNat a.natAbs ∣ b
  | .ofNat _, _, h => h | .negSucc _, _, ⟨q, hq⟩ => ⟨-q, by rw [z_mul_neg, ← z_neg_mul]; exact hq⟩
theorem z_dvd_natAbs_r : ∀ {a b : Int}, a ∣ Int.ofNat b.natAbs → a ∣ b
  | _, .ofNat _, h => h | _, .negSucc _, ⟨q, hq⟩ => ⟨-q, by rw [z_mul_neg, ← hq]; rfl⟩
theorem ite_natAbs_neg (P : Prop) [d : Decidable P] (k : Nat) :
    (ite P (Int.ofNat k) (-Int.ofNat k)).natAbs = k := by
  cases d with | isTrue _ => rfl | isFalse _ => exact z_natAbs_neg (Int.ofNat k)
theorem z_pow_natAbs (m : Int) (n : Nat) : (m ^ n).natAbs = m.natAbs ^ n := by
  cases m with | ofNat _ => rfl | negSucc a => exact ite_natAbs_neg (n % 2 = 0) ((a + 1) ^ n)
theorem z_natCast_pow (p : Nat) : ∀ n : Nat, (Int.ofNat p) ^ n = Int.ofNat (p ^ n)
  | 0 => rfl | n + 1 => by change (Int.ofNat p) ^ n * Int.ofNat p = Int.ofNat (p ^ n * p); rw [z_natCast_pow p n]; rfl
theorem z_pow_dvd_pow (m : Int) {a b : Nat} (h : a ≤ b) : m ^ a ∣ m ^ b :=
  z_dvd_of_natAbs (z_dvd_natAbs_r (by
    rw [z_pow_natAbs, z_pow_natAbs]
    exact ⟨Int.ofNat (m.natAbs ^ (b - a)),
      congrArg Int.ofNat ((congrArg (m.natAbs ^ ·) (n_add_sub_cancel h).symm).trans (n_pow_add m.natAbs a (b - a)))⟩))
theorem fin_choice : ∀ {n : Nat} {α : Type} (Q : Fin n → α → Prop), (∀ i, ∃ a, Q i a) → ∃ f : Fin n → α, ∀ i, Q i (f i)
  | 0, _, _, _ => ⟨fun i => Fin.elim0 i, fun i => Fin.elim0 i⟩
  | _ + 1, _, Q, h =>
    let ⟨a₀, ha₀⟩ := h fz; let ⟨g, hg⟩ := fin_choice (fun i => Q (fsucc i)) (fun i => h (fsucc i))
    ⟨fun | ⟨0, _⟩ => a₀ | ⟨k + 1, hk⟩ => g ⟨k, Nat.lt_of_succ_lt_succ hk⟩,
     fun | ⟨0, _⟩ => ha₀ | ⟨k + 1, hk⟩ => hg ⟨k, Nat.lt_of_succ_lt_succ hk⟩⟩
def countTrue : ∀ {n : Nat}, (Fin n → Bool) → Nat
  | 0, _ => 0 | _ + 1, P => (match P fz with | true => 1 | false => 0) + countTrue (fun i => P (fsucc i))
theorem countTrue_compl : ∀ {n : Nat} (P : Fin n → Bool), countTrue (fun i => !P i) + countTrue P = n
  | 0, _ => rfl | _ + 1, P => by
    dsimp only [countTrue]; have ih := countTrue_compl (fun i => P (fsucc i))
    cases P fz with
    | false => exact (n_swap4 1 _ 0 _).trans (by rw [Nat.add_zero, Nat.add_comm 1, ih])
    | true => exact (n_swap4 0 _ 1 _).trans (by rw [Nat.zero_add, Nat.add_comm 1, ih])
theorem countTrue_split : ∀ {n : Nat} (P Q : Fin n → Bool),
    (∀ i, Q i = true → P i = true) → countTrue (fun i => P i && !Q i) + countTrue Q = countTrue P
  | 0, _, _, _ => rfl | _ + 1, P, Q, h => by
    dsimp only [countTrue]
    have ih : countTrue (fun i => P (fsucc i) && !Q (fsucc i)) + countTrue (fun i => Q (fsucc i)) = countTrue (fun i => P (fsucc i)) :=
      countTrue_split (fun i => P (fsucc i)) (fun i => Q (fsucc i)) fun i => h (fsucc i)
    cases hp : P fz with
    | false => cases hq : Q fz with
      | false => change (0 + _) + (0 + _) = 0 + _; rw [Nat.zero_add, Nat.zero_add, Nat.zero_add]; exact ih
      | true => exact False.elim (Bool.noConfusion (hp ▸ h fz hq))
    | true => cases hq : Q fz with
      | false => change (1 + _) + (0 + _) = 1 + _; rw [Nat.zero_add, n_add_assoc, ih]
      | true => change (0 + _) + (1 + _) = 1 + _; rw [Nat.zero_add, Nat.add_comm _ (1 + _), n_add_assoc, Nat.add_comm (countTrue fun i => Q (fsucc i)) _, ih]
theorem oneTrue : ∀ {n : Nat} (Q : Fin n → Bool), 1 ≤ countTrue Q → ∃ i : Fin n, Q i = true
  | 0, _, h => False.elim (Nat.not_lt_zero _ h) | _ + 1, Q, h => by
    cases hq : Q fz with
    | true => exact ⟨fz, hq⟩
    | false => dsimp only [countTrue] at h; rw [hq, Nat.zero_add] at h; exact let ⟨i, hi⟩ := oneTrue (fun i => Q (fsucc i)) h; ⟨fsucc i, hi⟩
theorem twoTrue : ∀ {n : Nat} (Q : Fin n → Bool), 2 ≤ countTrue Q → ∃ a b : Fin n, a.val < b.val ∧ Q a = true ∧ Q b = true
  | 0, _, h => False.elim (Nat.not_lt_zero _ (Nat.lt_of_succ_lt h)) | _ + 1, Q, h => by
    cases hq : Q fz with
    | true => dsimp only [countTrue] at h; rw [hq, Nat.add_comm 1] at h; exact let ⟨b, hb⟩ := oneTrue (fun i => Q (fsucc i)) (Nat.le_of_succ_le_succ h); ⟨fz, fsucc b, Nat.zero_lt_succ b.val, hq, hb⟩
    | false => dsimp only [countTrue] at h; rw [hq, Nat.zero_add] at h; exact let ⟨a, b, hab, ha, hb⟩ := twoTrue (fun i => Q (fsucc i)) h; ⟨fsucc a, fsucc b, Nat.succ_lt_succ hab, ha, hb⟩
theorem bAndE {a b : Bool} (h : (a && b) = true) : a = true ∧ b = true := by
  cases a with | false => exact False.elim (Bool.noConfusion h) | true => cases b with | false => exact False.elim (Bool.noConfusion h) | true => exact ⟨rfl, rfl⟩
theorem fin_pigeonhole_subset : ∀ {R n : Nat} (P : Fin n → Bool) (f : Fin n → Fin R),
    R < countTrue P → ∃ a b : Fin n, a.val < b.val ∧ P a = true ∧ P b = true ∧ f a = f b
  | 0, _, P, f, h => let ⟨i, _⟩ := oneTrue P h; False.elim (Nat.not_lt_zero _ (f i).isLt)
  | R' + 1, _, P, f, h => by
    let isL : Fin _ → Bool := fun i => P i && Nat.beq (f i).val R'
    have h2 : 2 ≤ countTrue isL → ∃ a b, a.val < b.val ∧ P a = true ∧ P b = true ∧ f a = f b := fun hge =>
      let ⟨a, b, hab, ha, hb⟩ := twoTrue isL hge; let ⟨hpa, hfa⟩ := bAndE ha; let ⟨hpb, hfb⟩ := bAndE hb
      ⟨a, b, hab, hpa, hpb, Fin.ext ((n_beq_eq hfa).trans (n_beq_eq hfb).symm)⟩
    exact match n_lt_or_eq_or_gt (countTrue isL) 2 with
    | Or.inr (Or.inl he) => h2 (he ▸ Nat.le_refl 2) | Or.inr (Or.inr hgt) => h2 (Nat.le_of_lt hgt)
    | Or.inl hlt2 => by
      let P' : Fin _ → Bool := fun i => P i && !isL i; have hsp := countTrue_split P isL fun i hi => (bAndE hi).1
      have hgt' : R' < countTrue P' := Nat.lt_of_succ_le (by
        rw [← hsp] at h; match hc : countTrue isL with
        | 0 => rw [hc, Nat.add_zero] at h; exact Nat.le_of_lt h
        | 1 => rw [hc] at h; exact Nat.le_of_succ_le_succ h
        | _ + 2 => rw [hc] at hlt2; exact False.elim (Nat.not_lt_of_le (Nat.succ_le_succ (Nat.succ_le_succ (Nat.zero_le _))) hlt2))
      have hlt_of : ∀ i, P' i = true → P i = true ∧ (f i).val < R' := fun i hi =>
        let ⟨hpi, hni⟩ := bAndE hi
        ⟨hpi, match hfi : Nat.beq (f i).val R' with
          | true =>
            let hft : false = true := by dsimp only [isL] at hni; rw [hpi, hfi] at hni; exact hni
            False.elim (Bool.noConfusion hft)
          | false => match n_lt_or_eq_or_gt (f i).val R' with
            | Or.inl hl => hl
            | Or.inr (Or.inl he) =>
              let htf : true = false := by rw [he] at hfi; exact (n_beq_self R').symm.trans hfi
              False.elim (Bool.noConfusion htf)
            | Or.inr (Or.inr hg) => False.elim (Nat.not_lt_of_le (Nat.succ_le_of_lt hg) (f i).isLt)⟩
      exact match R', f, hgt', hlt_of with
      | 0, _, h0, hlt0 => let ⟨i, hi⟩ := oneTrue P' h0; False.elim (Nat.not_lt_zero _ (hlt0 i hi).2)
      | R'' + 1, fg, h1, hlt1 =>
        let f' : Fin _ → Fin (R'' + 1) := fun i => match Nat.decLt (fg i).val (R'' + 1) with | isTrue hlt => ⟨(fg i).val, hlt⟩ | isFalse _ => fz
        let ⟨a, b, hab, ha, hb, hfeq⟩ := fin_pigeonhole_subset P' f' h1
        let ⟨hpa, hla⟩ := hlt1 a ha; let ⟨hpb, hlb⟩ := hlt1 b hb
        let fval : ∀ x, (fg x).val < R'' + 1 → (f' x).val = (fg x).val := fun x hx => by
          dsimp only [f']; cases Nat.decLt (fg x).val (R'' + 1) with | isFalse hn => exact False.elim (hn hx) | isTrue _ => rfl
        ⟨a, b, hab, hpa, hpb, Fin.ext ((fval a hla).symm.trans ((congrArg Fin.val hfeq).trans (fval b hlb)))⟩

end EmeraldInt
