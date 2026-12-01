"""Aprendizado por reforço: rede numpy, buffer, DQN, ambiente, demonstrações e política DQN."""
import random
import tempfile
import unittest
from pathlib import Path

import numpy as np

import vgc_ai.engine.abilities  # noqa: F401
from vgc_ai.bridge.dqn_policy import DQNPolicy
from vgc_ai.bridge.policy import HeuristicPolicy, RandomPolicy, make_policy
from vgc_ai.bridge.runner import play_match
from vgc_ai.engine.observe import ACTION_SIZE, MOVE_ACTIONS, OBS_SIZE, feature_names
from vgc_ai.rl.dqn import DQNAgent, FrozenAgent
from vgc_ai.rl.env import BattleEnv
from vgc_ai.rl.nn import MLP, Adam
from vgc_ai.rl.replay import LabelBuffer, NStepAccumulator, ReplayBuffer
from vgc_ai.rl.train import (EVAL_SEED, VALID_SEED, BestModel, OpponentPool, collect_dagger, collect_demos, collect_greedy,
                             describe_tally, evaluate, make_env, train, wilson_interval)


def play_random(env, seed, rng):
    obs, mask = env.reset(seed=seed)
    done, total, kinds = False, 0.0, []
    while not done:
        kinds.append(env.decision_kind)
        obs, mask, r, done, info = env.step(rng.choice([i for i, m in enumerate(mask) if m]))
        total += r
    return total, kinds


class TestMLP(unittest.TestCase):
    def test_gradient_matches_finite_differences(self):
        rng = np.random.default_rng(0)
        net = MLP((5, 7, 4), rng)
        x = rng.standard_normal((6, 5)).astype(np.float64)
        for i in range(len(net.W)):                         # float64 para a checagem numérica
            net.W[i] = net.W[i].astype(np.float64)
            net.b[i] = (rng.standard_normal(net.b[i].shape) * 0.1).astype(np.float64)
        target = rng.standard_normal((6, 4))

        def loss():
            out = net.forward(x.astype(np.float64))
            return float(0.5 * ((out - target) ** 2).sum())

        out, cache = net.forward(x, keep=True)
        grads = net.backward(cache, (out - target).astype(np.float64))
        eps = 1e-5
        for p, g in zip(net.params(), grads):
            flat, gflat = p.reshape(-1), g.reshape(-1)
            for k in rng.choice(len(flat), size=min(6, len(flat)), replace=False):
                old = flat[k]
                flat[k] = old + eps
                up = loss()
                flat[k] = old - eps
                down = loss()
                flat[k] = old
                self.assertAlmostEqual((up - down) / (2 * eps), gflat[k], delta=1e-3 * max(1.0, abs(gflat[k])))

    def test_adam_fits_a_small_regression(self):
        rng = np.random.default_rng(1)
        net = MLP((3, 16, 1), rng)
        opt = Adam(net.params(), lr=1e-2)
        x = rng.standard_normal((64, 3)).astype(np.float32)
        y = (x[:, :1] * 2 - x[:, 1:2]).astype(np.float32)
        first = None
        for _ in range(400):
            out, cache = net.forward(x, keep=True)
            loss = float(((out - y) ** 2).mean())
            first = first if first is not None else loss
            opt.step(net.backward(cache, 2 * (out - y) / len(x)))
        self.assertLess(loss, first * 0.1)

    def test_clip_limits_the_update(self):
        net = MLP((2, 2), np.random.default_rng(0))
        before = [p.copy() for p in net.params()]
        Adam(net.params(), lr=1.0, clip=1e-6).step([np.full_like(p, 1e6) for p in net.params()])
        self.assertTrue(all(np.isfinite(p).all() for p in net.params()))
        self.assertTrue(any((a != b).any() for a, b in zip(before, net.params())))

    def test_copy_from(self):
        rng = np.random.default_rng(2)
        a, b = MLP((3, 4, 2), rng), MLP((3, 4, 2), rng)
        b.copy_from(a)
        x = rng.standard_normal((2, 3)).astype(np.float32)
        np.testing.assert_allclose(a.forward(x), b.forward(x))


class TestReplay(unittest.TestCase):
    def test_ring_overwrites_and_samples(self):
        buf = ReplayBuffer(3, 2, 4)
        for i in range(5):
            buf.add([i, i], [1, 0, 1, 0], i % 4, float(i), [i + 1, i + 1], [0, 1, 0, 1], i == 4)
        self.assertEqual(len(buf), 3)
        self.assertEqual(sorted(buf.reward.tolist()), [2.0, 3.0, 4.0])
        obs, mask, act, rew, nobs, nmask, done = buf.sample(5, np.random.default_rng(0))
        self.assertEqual((obs.shape, mask.shape, nmask.shape, act.shape), ((5, 2), (5, 4), (5, 4), (5,)))
        self.assertEqual(mask.dtype, bool)


class TestLabelBuffer(unittest.TestCase):
    def test_ring_overwrites_and_samples(self):
        buf = LabelBuffer(3, 4, 5)
        for i in range(5):
            buf.add(np.full(4, i), [1, 0, 0, 0, 0], i % 5)
        self.assertEqual(len(buf), 3)
        obs, mask, act = buf.sample(20, np.random.default_rng(0))
        self.assertEqual((obs.shape, mask.shape, act.shape), ((20, 4), (20, 5), (20,)))
        self.assertTrue(set(obs[:, 0].tolist()) <= {2.0, 3.0, 4.0})


class TestEvaluationHelpers(unittest.TestCase):
    def test_wilson_interval_known_values(self):
        rate, lo, hi = wilson_interval(50, 100)
        self.assertAlmostEqual(rate, 0.5)
        self.assertAlmostEqual(lo, 0.404, places=2)
        self.assertAlmostEqual(hi, 0.596, places=2)

    def test_wilson_interval_edges_and_width(self):
        rate, lo, hi = wilson_interval(0, 10)
        self.assertEqual((rate, lo), (0.0, 0.0))
        self.assertAlmostEqual(hi, 0.278, places=2)
        self.assertEqual(wilson_interval(10, 10)[2], 1.0)
        self.assertEqual(wilson_interval(0, 0), (0.0, 0.0, 1.0))
        narrow = wilson_interval(200, 400)
        wide = wilson_interval(50, 100)
        self.assertLess(narrow[2] - narrow[1], wide[2] - wide[1])      # mais partidas, intervalo menor

    def test_describe_tally(self):
        text = describe_tally({"a": 44, "b": 56, "draws": 0, "unfinished": 0, "matches": 100})
        self.assertTrue(text.startswith("44/100 (44%, IC95% 35%–54%)"), text)
        self.assertNotIn("[", text)
        extra = describe_tally({"a": 1, "b": 1, "draws": 1, "unfinished": 1, "matches": 4})
        self.assertIn("1 empates", extra)
        self.assertIn("1 sem fim", extra)

    def test_seed_ranges_stay_away_from_training_seeds(self):
        self.assertNotEqual(EVAL_SEED, VALID_SEED)
        for seed in (EVAL_SEED, VALID_SEED):
            self.assertGreater(seed, 100_000_000)       # longe de episódios (0..), demos e DAgger (<= ~700.000 + n)

    def test_best_model_keeps_the_best_and_restores_it(self):
        agent = DQNAgent(4, 5, hidden=(8,), seed=0)
        best = BestModel()
        with self.assertRaises(ValueError):
            best.restore(agent)
        first = agent.get_weights()
        self.assertTrue(best.consider(agent, 0.40, "a"))
        for w in agent.online.params():
            w += 1.0
        self.assertFalse(best.consider(agent, 0.40, "b"))              # empate: fica o mais antigo
        self.assertFalse(best.consider(agent, 0.30, "c"))
        self.assertEqual((best.score, best.label), (0.40, "a"))
        self.assertTrue(best.consider(agent, 0.55, "d"))
        moved = agent.get_weights()
        for w in agent.online.params():
            w -= 5.0
        best.restore(agent)
        for got, want in zip(agent.online.params(), moved):
            self.assertTrue(np.array_equal(got, want))
        self.assertFalse(np.array_equal(moved[0], first[0]))

    def test_get_and_set_weights_sync_the_target(self):
        a, b = DQNAgent(4, 5, hidden=(8,), seed=1), DQNAgent(4, 5, hidden=(8,), seed=2)
        x = np.linspace(-1, 1, 4).astype(np.float32)[None, :]
        self.assertFalse(np.allclose(a.online.forward(x), b.online.forward(x)))
        b.set_weights(a.get_weights())
        self.assertTrue(np.allclose(a.online.forward(x), b.online.forward(x)))
        self.assertTrue(np.allclose(b.target.forward(x), b.online.forward(x)))
        snap = a.get_weights()
        snap[0][...] = 0.0                                              # é cópia: não mexe no agente
        self.assertFalse(np.array_equal(a.online.params()[0], snap[0]))


class TestNStep(unittest.TestCase):
    @staticmethod
    def feed(acc, rewards, last_done=True):
        out = []
        for t, r in enumerate(rewards):
            done = last_done and t == len(rewards) - 1
            out += acc.push(f"s{t}", f"m{t}", t, r, f"s{t + 1}", f"m{t + 1}", done)
        return out

    def test_one_step_is_the_plain_transition(self):
        out = self.feed(NStepAccumulator(1, 0.5), [1.0, 2.0, 4.0])
        self.assertEqual([(t[0], t[2], t[3], t[4], t[6]) for t in out],
                         [("s0", 0, 1.0, "s1", 0.0), ("s1", 1, 2.0, "s2", 0.0), ("s2", 2, 4.0, "s3", 1.0)])

    def test_three_step_returns_and_terminal_flush(self):
        out = self.feed(NStepAccumulator(3, 0.5), [1.0, 2.0, 4.0, 8.0, 16.0])
        got = [(t[0], round(t[3], 6), t[4], t[6]) for t in out]
        self.assertEqual(got, [
            ("s0", 1 + 0.5 * 2 + 0.25 * 4, "s3", 0.75),        # janela cheia: alvo R + g^3 V (done guarda 1 - g^2)
            ("s1", 2 + 0.5 * 4 + 0.25 * 8, "s4", 0.75),
            ("s2", 4 + 0.5 * 8 + 0.25 * 16, "s5", 1.0),        # a janela que atinge o fim já é terminal
            ("s3", 8 + 0.5 * 16, "s5", 1.0),
            ("s4", 16.0, "s5", 1.0)])

    def test_every_step_yields_exactly_one_transition(self):
        for n in (1, 2, 3, 5):
            for length in (1, 2, 4, 9):
                out = self.feed(NStepAccumulator(n, 0.9), [1.0] * length)
                self.assertEqual(len(out), length, (n, length))
                self.assertEqual([t[2] for t in out], list(range(length)))        # na ordem, sem pular nenhum

    def test_accumulator_is_reusable_across_episodes_and_validates_n(self):
        acc = NStepAccumulator(3, 0.5)
        self.feed(acc, [1.0, 1.0])
        self.assertEqual(len(acc.window), 0)
        with self.assertRaises(ValueError):
            NStepAccumulator(0, 0.5)

    def test_target_uses_gamma_to_the_n(self):
        agent = DQNAgent(4, 5, hidden=(8,), gamma=0.5, seed=0)
        obs = np.linspace(-1, 1, 4).astype(np.float32)[None, :]
        mask = np.ones((1, 5), dtype=bool)
        one = agent.targets(np.array([0.0]), obs, mask, np.array([0.0]))             # g * V
        three = agent.targets(np.array([3.0]), obs, mask, np.array([0.75]))          # R + g^3 * V
        self.assertAlmostEqual(float(three[0]), 3.0 + 0.25 * float(one[0]), places=5)
        self.assertAlmostEqual(float(agent.targets(np.array([3.0]), obs, mask, np.array([1.0]))[0]), 3.0)


class TestCriticWarmup(unittest.TestCase):
    def agent(self, **kw):
        return DQNAgent(4, 5, hidden=(16,), batch_size=8, min_buffer=8, lr=5e-3, gamma=0.5, seed=0, **kw)

    def test_greedy_actions_match_single_act_and_respect_the_mask(self):
        frozen = DQNAgent(4, 5, hidden=(8,), seed=3).snapshot()
        rng = np.random.default_rng(0)
        obs = rng.standard_normal((12, 4)).astype(np.float32)
        mask = rng.random((12, 5)) < 0.6
        mask[:, 0] = True
        batch = frozen.greedy_actions(obs, mask)
        for i in range(12):
            self.assertEqual(int(batch[i]), frozen.act(obs[i], mask[i], greedy=True))
            self.assertTrue(mask[i, batch[i]])

    def test_policy_evaluation_target_follows_the_given_policy(self):
        agent = self.agent()
        other = DQNAgent(4, 5, hidden=(16,), seed=9).snapshot()                  # política diferente da online
        rng = np.random.default_rng(1)
        next_obs = rng.standard_normal((6, 4)).astype(np.float32)
        next_mask = np.ones((6, 5), dtype=bool)
        rew, done = np.full(6, 2.0, dtype=np.float32), np.zeros(6, dtype=np.float32)
        got = agent.targets(rew, next_obs, next_mask, done, policy=other)
        a = other.greedy_actions(next_obs, next_mask)
        want = rew + 0.5 * agent.target.forward(next_obs)[np.arange(6), a]
        self.assertTrue(np.allclose(got, want, atol=1e-5))
        terminal = agent.targets(rew, next_obs, next_mask, np.ones(6, dtype=np.float32), policy=other)
        self.assertTrue(np.allclose(terminal, rew))                               # fim de jogo: sem valor futuro

    def test_warmup_calibrates_values_without_changing_the_policy(self):
        agent = self.agent()
        frozen = agent.snapshot()
        rng = np.random.default_rng(2)
        obs = rng.standard_normal((24, 4)).astype(np.float32)
        mask = np.ones((24, 5), dtype=bool)
        greedy = frozen.greedy_actions(obs, mask)
        for i in range(24):                                                       # jogadas gulosas do clone, recompensa 1, fim
            agent.remember(obs[i], mask[i], int(greedy[i]), 1.0, obs[i], mask[i], True)
        losses = agent.warmup(500, frozen)
        self.assertLess(sum(losses[-20:]) / 20, sum(losses[:20]) / 20)
        q = agent.online.forward(obs)
        self.assertTrue((q.argmax(axis=1) == greedy).all())                       # a política (argmax) não mudou
        self.assertLess(float(np.abs(q[np.arange(24), greedy] - 1.0).max()), 0.25)    # e Q(s, a) ~ retorno (1.0)

    def test_warmup_needs_data(self):
        agent = self.agent()
        with self.assertRaises(ValueError):
            agent.warmup(5, agent.snapshot())

    def test_expert_scale_shrinks_demos_and_margin(self):
        agent = DQNAgent(4, 5, hidden=(8,), batch_size=8, min_buffer=8, demo_ratio=0.5, margin_weight=1.0, seed=0)
        for _ in range(20):
            agent.remember(np.ones(4), [1] * 5, 1, 0.0, np.ones(4), [1] * 5, False)
            agent.add_demo(np.ones(4), [1] * 5, 2, 0.0, np.ones(4), [1] * 5, False)
        self.assertEqual(int(agent._sample()[1].sum()), 4)                          # 8 * 0,5 * 1,0
        agent.set_expert_scale(0.5)
        self.assertEqual(int(agent._sample()[1].sum()), 2)
        agent.set_expert_scale(0.0)
        self.assertEqual(int(agent._sample()[1].sum()), 0)                          # só reforço
        agent.set_expert_scale(7)
        self.assertEqual(agent.expert_scale, 1.0)                                   # limitado a 0..1
        agent.set_expert_scale(-1)
        self.assertEqual(agent.expert_scale, 0.0)

    def test_scale_zero_turns_the_margin_off(self):
        a = DQNAgent(4, 5, hidden=(8,), seed=0, margin_weight=1.0)
        b = DQNAgent(4, 5, hidden=(8,), seed=0, margin_weight=0.0)
        rng = np.random.default_rng(4)
        obs = rng.standard_normal((8, 4)).astype(np.float32)
        mask = np.ones((8, 5), dtype=bool)
        args = (obs, mask, np.arange(8) % 5, np.ones(8, dtype=np.float32), obs, mask, np.ones(8, dtype=np.float32))
        is_demo = np.ones(8, dtype=bool)
        with_margin = a.learn_on(*args, is_demo=is_demo)
        a2 = DQNAgent(4, 5, hidden=(8,), seed=0, margin_weight=1.0)
        a2.set_expert_scale(0.0)
        self.assertAlmostEqual(a2.learn_on(*args, is_demo=is_demo), b.learn_on(*args, is_demo=is_demo), places=6)
        self.assertGreater(with_margin, b.learn_on(*args, is_demo=is_demo) - 1e-9)


class TestAgent(unittest.TestCase):
    def agent(self, **kw):
        kw.setdefault("hidden", (16,))
        kw.setdefault("batch_size", 8)
        kw.setdefault("min_buffer", 8)
        return DQNAgent(4, 5, seed=0, **kw)

    def test_actions_are_always_legal(self):
        agent = self.agent(eps_start=1.0)
        mask = [0, 1, 0, 1, 0]
        picked = {agent.act(np.ones(4), mask) for _ in range(300)}
        self.assertEqual(picked, {1, 3})
        self.assertIn(agent.act(np.ones(4), mask, greedy=True), (1, 3))
        with self.assertRaises(ValueError):
            agent.act(np.ones(4), [0] * 5)

    def test_greedy_picks_the_best_legal_q(self):
        agent = self.agent()
        agent.online.W[-1][...] = 0
        agent.online.b[-1][...] = [9, 1, 5, 2, 7]
        self.assertEqual(agent.act(np.ones(4), [0, 1, 1, 1, 0], greedy=True), 2)
        self.assertEqual(agent.act(np.ones(4), [1, 0, 0, 0, 1], greedy=True), 0)

    def test_epsilon_schedule(self):
        agent = self.agent(eps_start=1.0, eps_end=0.1, eps_decay_steps=100)
        self.assertEqual(agent.epsilon, 1.0)
        agent.act_steps = 50
        self.assertAlmostEqual(agent.epsilon, 0.55)
        agent.act_steps = 1000
        self.assertAlmostEqual(agent.epsilon, 0.1)

    def test_double_dqn_target_and_terminal_handling(self):
        agent = self.agent(gamma=0.5, double=True)
        for net, bias in ((agent.online, [1, 8, 3, 0, 0]), (agent.target, [4, 2, 6, 0, 0])):
            net.W[-1][...] = 0
            net.b[-1][...] = bias
        nobs = np.ones((3, 4), dtype=np.float32)
        nmask = np.array([[1, 1, 1, 0, 0], [1, 0, 1, 0, 0], [0, 0, 0, 0, 0]], dtype=bool)
        t = agent.targets(np.array([1.0, 1.0, 1.0], np.float32), nobs, nmask, np.array([0.0, 0.0, 0.0], np.float32))
        # linha 0: online escolhe a ação 1 (8) -> alvo vale 2; linha 1: online entre {0,2} escolhe 2 (3) -> alvo 6;
        # linha 2: sem ações legais (terminal) -> 0
        np.testing.assert_allclose(t, [1 + 0.5 * 2, 1 + 0.5 * 6, 1.0])
        done = agent.targets(np.array([1.0], np.float32), nobs[:1], nmask[:1], np.array([1.0], np.float32))
        np.testing.assert_allclose(done, [1.0])
        plain = self.agent(gamma=0.5, double=False)
        plain.target.W[-1][...] = 0
        plain.target.b[-1][...] = [4, 2, 6, 0, 0]
        np.testing.assert_allclose(plain.targets(np.array([0.0], np.float32), nobs[:1], nmask[:1],
                                                 np.array([0.0], np.float32)), [3.0])

    def test_learning_fits_fixed_targets(self):
        agent = self.agent(lr=5e-3, margin_weight=0.0)
        rng = np.random.default_rng(3)
        obs = rng.standard_normal((8, 4)).astype(np.float32)
        mask = np.ones((8, 5), dtype=bool)
        act = np.arange(8) % 5
        rew = np.where(act == 2, 1.0, -1.0).astype(np.float32)
        nobs = np.zeros_like(obs)
        nmask = np.zeros((8, 5), dtype=bool)
        done = np.ones(8, dtype=np.float32)
        first = agent.learn_on(obs, mask, act, rew, nobs, nmask, done)
        for _ in range(300):
            last = agent.learn_on(obs, mask, act, rew, nobs, nmask, done)
        self.assertLess(last, first * 0.05)

    def test_margin_loss_makes_the_expert_action_win(self):
        agent = self.agent(lr=5e-3, margin_weight=1.0)
        rng = np.random.default_rng(4)
        obs = rng.standard_normal((16, 4)).astype(np.float32)
        mask = np.ones((16, 5), dtype=bool)
        act = (np.arange(16) % 3 + 1).astype(np.int64)
        rew = np.zeros(16, dtype=np.float32)
        for i in range(16):
            agent.add_demo(obs[i], mask[i], act[i], rew[i], np.zeros(4), np.zeros(5, dtype=bool), True)
        agent.pretrain(600)
        greedy = [agent.act(obs[i], mask[i], greedy=True) for i in range(16)]
        self.assertGreaterEqual(sum(g == a for g, a in zip(greedy, act)), 15)

    def test_mixed_batches_use_both_buffers(self):
        agent = self.agent(demo_ratio=0.25)
        for i in range(10):
            agent.remember(np.ones(4), [1] * 5, 1, 0.0, np.ones(4), [1] * 5, False)
            agent.add_demo(np.ones(4), [1] * 5, 2, 0.0, np.ones(4), [1] * 5, False)
        cols, is_demo = agent._sample()
        self.assertEqual((int(is_demo.sum()), len(is_demo)), (2, 8))
        self.assertTrue((cols[2][is_demo] == 2).all() and (cols[2][~is_demo] == 1).all())
        only_demo = self.agent()
        only_demo.add_demo(np.ones(4), [1] * 5, 2, 0.0, np.ones(4), [1] * 5, False)
        cols, is_demo = only_demo._sample()
        self.assertTrue(is_demo.all())

    def test_labels_enter_expert_share_without_td(self):
        agent = self.agent(demo_ratio=0.5)
        for i in range(10):
            agent.remember(np.ones(4), [1] * 5, 1, 0.0, np.ones(4), [1] * 5, False)
            agent.add_demo(np.ones(4), [1] * 5, 2, 0.0, np.ones(4), [1] * 5, False)
            agent.add_label(np.ones(4), [1] * 5, 3)
        self.assertEqual(agent.n_expert(), 20)
        cols, is_demo, td = agent._sample(with_td=True)
        self.assertEqual(len(is_demo), 8)
        self.assertEqual(int(is_demo.sum()), 4)                       # metade do lote é especialista
        act = cols[2]
        self.assertTrue((act[~is_demo] == 1).all())                   # o resto vem do buffer do agente
        self.assertEqual(set(act[is_demo].tolist()) <= {2, 3}, True)
        self.assertTrue((td[~is_demo] == 1).all())
        self.assertTrue((td[is_demo & (act == 3)] == 0).all())        # rótulo: sem TD
        self.assertTrue((td[is_demo & (act == 2)] == 1).all())        # demonstração completa: com TD
        _, _, pre_td = agent._sample(8, with_td=True)                  # o arranque usa só o especialista
        self.assertEqual(len(pre_td), 8)

    def test_labels_alone_make_the_agent_ready_and_trainable(self):
        agent = self.agent(lr=5e-3, margin_weight=1.0)
        rng = np.random.default_rng(7)
        obs = rng.standard_normal((16, 4)).astype(np.float32)
        mask = np.ones((16, 5), dtype=bool)
        act = (np.arange(16) % 3 + 1).astype(np.int64)
        for i in range(16):
            agent.add_label(obs[i], mask[i], act[i])
        self.assertTrue(agent.ready())
        agent.pretrain(600)
        greedy = [agent.act(obs[i], mask[i], greedy=True) for i in range(16)]
        self.assertGreaterEqual(sum(g == a for g, a in zip(greedy, act)), 15)

    def test_td_mask_zero_turns_off_the_td_term(self):
        agent = self.agent(margin_weight=0.0)
        rng = np.random.default_rng(1)
        obs = rng.standard_normal((8, 4)).astype(np.float32)
        mask = np.ones((8, 5), dtype=bool)
        act = np.arange(8) % 5
        rew = np.full(8, 5.0, dtype=np.float32)
        before = [p.copy() for p in agent.online.params()]
        loss = agent.learn_on(obs, mask, act, rew, obs, mask, np.ones(8, dtype=np.float32), td_mask=np.zeros(8))
        self.assertEqual(loss, 0.0)
        for b, a in zip(before, agent.online.params()):
            self.assertTrue(np.array_equal(b, a))
        loss = agent.learn_on(obs, mask, act, rew, obs, mask, np.ones(8, dtype=np.float32))     # sem máscara: aprende
        self.assertGreater(loss, 0.0)

    def test_not_ready_returns_none(self):
        self.assertIsNone(self.agent(min_buffer=100).learn())

    def test_save_and_load_roundtrip(self):
        agent = self.agent(eps_start=0.3, gamma=0.9)
        agent.act_steps = 123
        obs = np.linspace(-1, 1, 4).astype(np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.npz"
            agent.save(path)
            loaded = DQNAgent.load(path)
        np.testing.assert_allclose(agent.q_values(obs), loaded.q_values(obs))
        self.assertEqual((loaded.act_steps, loaded.gamma, loaded.eps_start), (123, 0.9, 0.3))

    def test_solves_a_toy_contextual_bandit(self):
        agent = DQNAgent(4, 4, hidden=(16,), lr=1e-2, batch_size=16, min_buffer=16, gamma=0.0,
                         eps_start=1.0, eps_end=0.1, eps_decay_steps=500, seed=1)
        mask = [1, 1, 1, 1]
        rng = random.Random(0)
        for _ in range(1500):
            s = rng.randrange(4)
            obs = np.eye(4, dtype=np.float32)[s]
            a = agent.act(obs, mask)
            r = 1.0 if a == (s + 1) % 4 else 0.0
            agent.remember(obs, mask, a, r, np.zeros(4), [0] * 4, True)
            agent.learn()
        best = [agent.act(np.eye(4, dtype=np.float32)[s], mask, greedy=True) for s in range(4)]
        self.assertEqual(best, [1, 2, 3, 0])


class TestEnv(unittest.TestCase):
    def test_reset_shapes_and_masks(self):
        env = BattleEnv(format="singles", opponent="random")
        obs, mask = env.reset(seed=1)
        self.assertEqual((len(obs), len(mask)), (OBS_SIZE, ACTION_SIZE))
        self.assertGreater(sum(mask), 0)
        self.assertEqual(env.decision_kind, "action")

    def test_illegal_action_and_finished_episode_raise(self):
        env = BattleEnv(format="singles", opponent="random")
        obs, mask = env.reset(seed=2)
        illegal = next(i for i, m in enumerate(mask) if not m)
        with self.assertRaises(ValueError):
            env.step(illegal)
        rng = random.Random(0)
        done = False
        while not done:
            obs, mask, r, done, info = env.step(rng.choice([i for i, m in enumerate(mask) if m]))
        with self.assertRaises(RuntimeError):
            env.step(0)

    def test_episode_reward_matches_outcome_without_shaping(self):
        env = BattleEnv(format="singles", opponent="random", ko_bonus=0.0)
        for seed in range(8):
            total, _ = play_random(env, seed, random.Random(seed))
            self.assertEqual(total, {0: 1.0, 1: -1.0, -1: 0.0}[env.winner])

    def test_ko_bonus_adds_shaping(self):
        plain = BattleEnv(format="singles", opponent="random", ko_bonus=0.0)
        shaped = BattleEnv(format="singles", opponent="random", ko_bonus=0.1)
        for seed in range(6):
            a, _ = play_random(plain, seed, random.Random(seed))
            b, _ = play_random(shaped, seed, random.Random(seed))
            foes = sum(q.fainted for q in shaped.battle.sides[1].team)
            mine = sum(q.fainted for q in shaped.battle.sides[0].team)
            self.assertAlmostEqual(b, a + 0.1 * (foes - mine), places=6)

    def test_hp_weight_shapes_the_reward(self):
        env = BattleEnv(format="singles", opponent="random", ko_bonus=0.0, hp_weight=1.0)
        base = BattleEnv(format="singles", opponent="random", ko_bonus=0.0)
        diffs = []
        for seed in range(6):
            a, _ = play_random(base, seed, random.Random(seed))
            b, _ = play_random(env, seed, random.Random(seed))
            diffs.append(abs(b - a))
        self.assertTrue(any(d > 1e-6 for d in diffs))

    def test_doubles_decide_one_pokemon_at_a_time(self):
        env = BattleEnv(format="doubles", opponent="random")
        obs, mask = env.reset(seed=3)
        self.assertEqual(env.decision_kind, "action")
        obs2, mask2, r, done, info = env.step(next(i for i, m in enumerate(mask) if m))
        self.assertFalse(done)
        self.assertEqual(r, 0.0)
        self.assertEqual(env.decision_kind, "action")                      # segundo Pokémon do mesmo turno
        self.assertNotEqual(obs, obs2)

    def test_replacement_decisions_only_offer_switches(self):
        env = BattleEnv(format="singles", opponent="random")
        seen = 0
        for seed in range(20):
            obs, mask = env.reset(seed=seed)
            rng = random.Random(seed)
            done = False
            while not done:
                if env.decision_kind == "replace":
                    seen += 1
                    self.assertTrue(all(i >= MOVE_ACTIONS for i, m in enumerate(mask) if m))
                    self.assertGreater(sum(mask), 0)
                    self.assertEqual(dict(zip(feature_names(), obs))["ativo.presente"], 0.0)
                obs, mask, r, done, info = env.step(rng.choice([i for i, m in enumerate(mask) if m]))
        self.assertGreater(seen, 0)

    def test_deterministic_per_seed(self):
        a, b = BattleEnv(format="singles", opponent="heuristic"), BattleEnv(format="singles", opponent="heuristic")
        self.assertEqual(play_random(a, 5, random.Random(1)), play_random(b, 5, random.Random(1)))

    def test_opponent_can_be_an_instance_or_a_factory(self):
        for spec in (HeuristicPolicy(), lambda rng: RandomPolicy(rng)):
            env = BattleEnv(format="singles", opponent=spec)
            total, _ = play_random(env, 4, random.Random(4))
            self.assertTrue(env.done)

    def test_max_turns_truncates(self):
        env = BattleEnv(format="singles", opponent="random", max_turns=1)
        obs, mask = env.reset(seed=1)
        obs, mask, r, done, info = env.step(next(i for i, m in enumerate(mask) if m))
        self.assertTrue(done)
        self.assertTrue(info.get("truncated") or "winner" in info)

    def test_expert_index_is_legal(self):
        env = BattleEnv(format="doubles", opponent="random")
        obs, mask = env.reset(seed=7)
        for _ in range(40):
            idx = env.expert_index()
            self.assertEqual(mask[idx], 1)
            obs, mask, r, done, info = env.step(idx)
            if done:
                break

    def test_bad_format(self):
        with self.assertRaises(ValueError):
            BattleEnv(format="triples")


class TestTraining(unittest.TestCase):
    def tiny_agent(self, **kw):
        return DQNAgent(OBS_SIZE, ACTION_SIZE, hidden=(16,), batch_size=16, min_buffer=32, eps_decay_steps=200, seed=0, **kw)

    def test_train_loop_runs_and_logs(self):
        agent, env, rows = self.tiny_agent(), BattleEnv(format="singles", opponent="random"), []
        hist = train(agent, env, 6, log_every=3, on_log=rows.append)
        self.assertEqual((len(hist["returns"]), len(hist["wins"])), (6, 6))
        self.assertEqual([r["episode"] for r in rows], [3, 6])
        self.assertGreater(len(agent.buffer), 0)
        self.assertGreater(len(hist["losses"]), 0)

    def test_collect_demos_and_pretrain(self):
        agent, env = self.tiny_agent(), BattleEnv(format="singles", opponent="random")
        rate = collect_demos(agent, env, 5)
        self.assertGreaterEqual(rate, 0.0)
        self.assertGreater(len(agent.demo), 20)
        losses = agent.pretrain(30)
        self.assertLess(losses[-1], losses[0])

    def test_collect_dagger_splits_demos_and_labels(self):
        agent, env = self.tiny_agent(), BattleEnv(format="singles", opponent="random")
        info = collect_dagger(agent, env, 4, beta=0.0, seed=5)
        self.assertEqual(len(agent.demo) + len(agent.labels), info["decisions"])
        self.assertEqual(len(agent.labels), info["labels"])
        self.assertGreater(info["decisions"], 8)
        self.assertTrue(0.0 <= info["agreement"] <= 1.0)
        self.assertEqual(info["labels"], round(info["decisions"] * (1 - info["agreement"])))
        self.assertTrue(((agent.labels.mask[:len(agent.labels)].sum(axis=1)) > 0).all())
        for i in range(len(agent.labels)):                       # o rótulo é uma ação legal
            self.assertTrue(agent.labels.mask[i, agent.labels.action[i]])

    def test_collect_dagger_with_beta_one_follows_the_expert(self):
        agent, env = self.tiny_agent(), BattleEnv(format="singles", opponent="random")
        info = collect_dagger(agent, env, 3, beta=1.0, seed=6)
        self.assertEqual((info["labels"], len(agent.labels)), (0, 0))
        self.assertIsNone(info["agreement"])
        self.assertEqual(len(agent.demo), info["decisions"])

    def test_dagger_improves_agreement_with_the_expert(self):
        agent, env = self.tiny_agent(), BattleEnv(format="singles", opponent="random")
        collect_demos(agent, env, 6)
        agent.pretrain(150)
        first = collect_dagger(agent, env, 3, beta=0.0, seed=20)["agreement"]
        for it in range(3):
            collect_dagger(agent, env, 3, beta=0.0, seed=30 + it * 3)
            agent.pretrain(150)
        last = collect_dagger(agent, env, 3, beta=0.0, seed=20)["agreement"]
        self.assertGreater(last, first)

    def test_train_with_n_step_stores_one_transition_per_decision(self):
        for n in (1, 3):
            agent, env = self.tiny_agent(), BattleEnv(format="singles", opponent="random")
            train(agent, env, 3, n_step=n)
            self.assertEqual(len(agent.buffer), agent.act_steps, n)          # cada decisão vira uma transição
            allowed = np.array([0.0, 1.0, 1 - agent.gamma ** (n - 1)])
            done = agent.buffer.done[:len(agent.buffer)]
            self.assertTrue(all(np.isclose(d, allowed, atol=1e-6).any() for d in done))       # 0, 1 ou 1 - g^(n-1)
            if n == 3:
                self.assertTrue(np.isclose(done, 1 - agent.gamma ** 2, atol=1e-6).any())      # houve janela cheia

    def test_frozen_agent_ignores_later_training_and_respects_the_mask(self):
        agent = self.tiny_agent()
        frozen = agent.snapshot()
        self.assertIsInstance(frozen, FrozenAgent)
        obs = np.linspace(-1, 1, OBS_SIZE).astype(np.float32)
        mask = np.zeros(ACTION_SIZE, dtype=bool)
        mask[[3, 7, 9]] = True
        before = frozen.act(obs, mask, greedy=True)
        self.assertIn(before, (3, 7, 9))
        for w in agent.online.params():
            w += 1.0                                                           # o agente muda...
        self.assertEqual(frozen.act(obs, mask, greedy=True), before)           # ...a cópia não
        self.assertFalse(np.array_equal(frozen.net.params()[0], agent.online.params()[0]))
        with self.assertRaises(ValueError):
            frozen.act(obs, np.zeros(ACTION_SIZE, dtype=bool))

    def test_opponent_pool_mixes_bases_and_snapshots(self):
        agent = self.tiny_agent()
        pool = OpponentPool(["random", "heuristic"], self_play=0.5, max_snapshots=2)
        kinds = {type(pool(random.Random(i))).__name__ for i in range(30)}
        self.assertEqual(kinds, {"RandomPolicy", "HeuristicPolicy"})            # sem cópias: só as bases
        for _ in range(3):
            pool.add_snapshot(agent)
        self.assertEqual(len(pool.snapshots), 2)                                 # guarda só as mais recentes
        kinds = {type(pool(random.Random(i))).__name__ for i in range(60)}
        self.assertEqual(kinds, {"RandomPolicy", "HeuristicPolicy", "DQNPolicy"})
        only_self = OpponentPool(["random"], self_play=1.0)
        only_self.add_snapshot(agent)
        self.assertTrue(all(isinstance(only_self(random.Random(i)), DQNPolicy) for i in range(10)))
        with self.assertRaises(ValueError):
            OpponentPool(["random"], self_play=1.5)

    def test_env_plays_full_episodes_against_a_pool(self):
        agent = self.tiny_agent()
        pool = OpponentPool(["heuristic"], self_play=1.0)
        pool.add_snapshot(agent)
        env = make_env("singles", pool)
        for seed in (1, 2):
            obs, mask = env.reset(seed=seed)
            done, steps = False, 0
            while not done and steps < 500:
                obs, mask, _, done, _ = env.step(int(np.flatnonzero(mask)[0]))
                steps += 1
            self.assertTrue(done)

    def test_collect_greedy_stores_on_policy_transitions_without_exploring(self):
        for n in (1, 3):
            agent, env = self.tiny_agent(), BattleEnv(format="singles", opponent="random")
            info = collect_greedy(agent, env, 3, n_step=n, seed=11)
            self.assertEqual(len(agent.buffer), info["transitions"], n)
            self.assertGreater(info["transitions"], 6)
            self.assertEqual(agent.act_steps, 0)                                    # nenhuma ação exploratória
            self.assertTrue(0.0 <= info["win_rate"] <= 1.0)

    def test_on_episode_callback(self):
        agent, env, seen = self.tiny_agent(), BattleEnv(format="singles", opponent="random"), []
        train(agent, env, 4, on_episode=seen.append)
        self.assertEqual(seen, [1, 2, 3, 4])

    def test_evaluate_is_deterministic_for_a_fixed_seed(self):
        agent = self.tiny_agent()
        first = evaluate(agent, "heuristic", 4, format="singles", seed=VALID_SEED)
        again = evaluate(agent, "heuristic", 4, format="singles", seed=VALID_SEED)
        self.assertEqual(first, again)

    def test_make_env_with_several_opponents(self):
        env = make_env("singles", ["random", "heuristic"])
        total, _ = play_random(env, 2, random.Random(2))
        self.assertTrue(env.done)

    def test_dqn_policy_plays_a_full_match_and_loads_by_name(self):
        agent = self.tiny_agent()
        res = play_match((DQNPolicy(agent), HeuristicPolicy()), seed=11, format="singles")
        self.assertTrue(res.finished)
        res2 = play_match((HeuristicPolicy(), DQNPolicy(agent)), seed=12, format="doubles")
        self.assertTrue(res2.finished)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.npz"
            agent.save(path)
            policy = make_policy(f"dqn:{path}")
        self.assertIsInstance(policy, DQNPolicy)
        self.assertTrue(play_match((policy, RandomPolicy(random.Random(1))), seed=13, format="singles").finished)

    def test_loading_a_model_from_another_observation_gives_a_clear_error(self):
        old = DQNAgent(OBS_SIZE - 32, ACTION_SIZE, hidden=(8,), seed=0)       # observação anterior às flags dos golpes
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.npz"
            old.save(path)
            with self.assertRaises(ValueError) as ctx:
                make_policy(f"dqn:{path}")
        self.assertIn("retreine", str(ctx.exception))
        self.assertIn(str(OBS_SIZE - 32), str(ctx.exception))

    def test_evaluate_returns_a_tally(self):
        out = evaluate(self.tiny_agent(), "random", 4, format="singles")
        self.assertEqual(out["a"] + out["b"] + out["draws"] + out["unfinished"], 4)

    def test_training_script_runs_end_to_end(self):
        import io
        from contextlib import redirect_stdout
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dqn.npz"
            buf = io.StringIO()
            with redirect_stdout(buf):
                train_dqn.main(["--episodes", "3", "--demo-episodes", "3", "--pretrain-steps", "20", "--hidden", "16",
                                "--eval-n", "2", "--log-every", "3", "--out", str(out)])
            self.assertTrue(out.exists())
        self.assertIn("Modelo salvo", buf.getvalue())

    def test_training_script_runs_dagger(self):
        import io
        from contextlib import redirect_stdout
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dqn.npz"
            buf = io.StringIO()
            with redirect_stdout(buf):
                train_dqn.main(["--episodes", "0", "--demo-episodes", "3", "--pretrain-steps", "20", "--hidden", "16",
                                "--dagger-iters", "2", "--dagger-episodes", "2", "--dagger-steps", "10",
                                "--eval-n", "2", "--out", str(out)])
            self.assertTrue(out.exists())
        text = buf.getvalue()
        self.assertIn("rodada  1", text)
        self.assertIn("rodada  2", text)
        self.assertIn("após o DAgger", text)

    def test_training_script_checkpoint_keeps_the_best_model(self):
        import io
        from contextlib import redirect_stdout
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dqn.npz"
            buf = io.StringIO()
            with redirect_stdout(buf):
                agent = train_dqn.main(["--episodes", "4", "--demo-episodes", "3", "--pretrain-steps", "20", "--hidden", "16",
                                        "--dagger-iters", "1", "--dagger-episodes", "2", "--dagger-steps", "10",
                                        "--checkpoint", "--checkpoint-every", "2", "--valid-n", "2", "--eval-n", "2",
                                        "--out", str(out)])
            saved = DQNAgent.load(out)
        text = buf.getvalue()
        self.assertIn("validação [arranque]", text)
        self.assertIn("validação [DAgger 1]", text)
        self.assertIn("validação [reforço 2]", text)
        self.assertIn("validação [reforço 4]", text)
        self.assertIn("← melhor até aqui", text)                       # a primeira validação sempre vira o melhor
        self.assertIn("Checkpoint escolhido", text)
        self.assertIn("avaliação final, melhor modelo", text)
        for got, want in zip(saved.online.params(), agent.online.params()):
            self.assertTrue(np.array_equal(got, want))                  # o arquivo é o modelo restaurado

    def test_checkpoint_options_are_validated(self):
        from contextlib import redirect_stderr
        import io
        from scripts import train_dqn
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            train_dqn.main(["--checkpoint", "--valid-n", "0"])

    def test_script_reinforcement_from_init_with_n_step_and_self_play(self):
        import io
        from contextlib import redirect_stdout
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp:
            clone, out = Path(tmp) / "clone.npz", Path(tmp) / "rl.npz"
            with redirect_stdout(io.StringIO()):
                train_dqn.main(["--episodes", "0", "--demo-episodes", "3", "--pretrain-steps", "20", "--hidden", "16",
                                "--eval-n", "0", "--out", str(clone)])
            buf = io.StringIO()
            with redirect_stdout(buf):
                agent = train_dqn.main(["--init", str(clone), "--demo-episodes", "2", "--pretrain-steps", "0",
                                        "--episodes", "4", "--eps-start", "0.1", "--n-step", "3", "--self-play", "0.5",
                                        "--snapshot-every", "2", "--checkpoint", "--checkpoint-every", "2",
                                        "--valid-n", "2", "--eval-n", "2", "--out", str(out)])
            self.assertTrue(out.exists())
            first = DQNAgent.load(clone)
        text = buf.getvalue()
        self.assertNotIn("Arranque:", text)                                     # --pretrain-steps 0 não repete o arranque
        self.assertIn("modelo inicial", text)
        self.assertIn("validação [inicial]", text)
        self.assertIn("n-step 3", text)
        self.assertIn("contra versões antigas do agente", text)
        self.assertIn("cópia do agente no episódio 2", text)
        self.assertIn("cópia do agente no episódio 4", text)
        self.assertEqual(agent.cfg["hidden"], first.cfg["hidden"])               # a arquitetura vem do modelo inicial
        self.assertGreater(len(agent.buffer), 0)

    def test_script_warmup_and_expert_decay(self):
        import io
        from contextlib import redirect_stdout
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp:
            clone, out = Path(tmp) / "clone.npz", Path(tmp) / "rl.npz"
            with redirect_stdout(io.StringIO()):
                train_dqn.main(["--episodes", "0", "--demo-episodes", "3", "--pretrain-steps", "20", "--hidden", "16",
                                "--eval-n", "0", "--out", str(clone)])
            buf = io.StringIO()
            with redirect_stdout(buf):
                agent = train_dqn.main(["--init", str(clone), "--demo-episodes", "2", "--pretrain-steps", "0",
                                        "--warmup-episodes", "3", "--warmup-steps", "12", "--expert-decay", "4",
                                        "--expert-floor", "0.1", "--episodes", "4", "--eps-start", "0.1",
                                        "--checkpoint", "--checkpoint-every", "2", "--valid-n", "2", "--eval-n", "2",
                                        "--out", str(out)])
        text = buf.getvalue()
        self.assertIn("Aquecimento do crítico", text)
        self.assertIn("validação [aquecimento]", text)
        self.assertIn("após o aquecimento", text)
        self.assertIn("especialista cai até 10% em 4 episódios", text)
        self.assertAlmostEqual(agent.expert_scale, 0.1)                              # 1 - 4/4 = 0, limitado ao piso

    def test_script_validates_warmup_options(self):
        import io
        from contextlib import redirect_stderr
        from scripts import train_dqn
        for bad in (["--warmup-steps", "5", "--demo-episodes", "2"],                  # sem --warmup-episodes
                    ["--warmup-steps", "5", "--warmup-episodes", "2"],                # sem agente treinado
                    ["--expert-floor", "1.5"], ["--expert-decay", "-1"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                train_dqn.main(bad)

    def test_script_init_rejects_a_model_with_another_observation(self):
        import io
        from contextlib import redirect_stderr
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "old.npz"
            DQNAgent(OBS_SIZE - 32, ACTION_SIZE, hidden=(8,), seed=0).save(old)
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit):
                train_dqn.main(["--init", str(old), "--episodes", "0"])
        self.assertIn("retreine", err.getvalue())

    def test_script_validates_the_new_options(self):
        import io
        from contextlib import redirect_stderr
        from scripts import train_dqn
        for bad in (["--n-step", "0"], ["--self-play", "1.5"], ["--snapshot-every", "0"], ["--max-snapshots", "0"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                train_dqn.main(bad)

    def test_dagger_needs_demos(self):
        from contextlib import redirect_stderr
        import io
        from scripts import train_dqn
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            train_dqn.main(["--dagger-iters", "1"])


if __name__ == "__main__":
    unittest.main()
