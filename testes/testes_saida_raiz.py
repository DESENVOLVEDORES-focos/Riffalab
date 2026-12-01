"""Salvar diretamente no destino, sem colisões ou perda de arquivos."""
import concurrent.futures
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import Config
from app.models import TrackMeta
from app.organizer import caminho_destino, salvar_sem_sobrescrever


class SaidaRaiz(unittest.TestCase):
    def test_nomes_de_musicas_e_caracteres_proibidos(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            for nome in ['November Rain', 'Bad Medicine', 'Sweet Child O\' Mine', 'Música / ao vivo']:
                alvo = caminho_destino(base, '{titulo}.mp3', TrackMeta(titulo=nome, artista='Guns N Roses'))
                self.assertEqual(alvo.parent, base.resolve())
                self.assertTrue(alvo.name.endswith('.mp3'))
                self.assertNotIn('/', alvo.name)

    def test_titulos_iguais_e_arquivo_identico_sem_perda(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            p = base / 'Música.mp3'; p.write_bytes(b'musica antiga')
            original = base / 'original'; original.write_bytes(b'musica nova')
            salvo, situacao = salvar_sem_sobrescrever(original, p)
            self.assertEqual(situacao, 'renomeado')
            self.assertEqual(salvo.name, 'Música (2).mp3')
            self.assertEqual(p.read_bytes(), b'musica antiga')
            self.assertEqual(salvo.read_bytes(), b'musica nova')
            novo = base / 'outro'; novo.write_bytes(b'musica nova')
            caminho, situacao = salvar_sem_sobrescrever(novo, p)
            self.assertEqual((caminho, situacao), (salvo, 'duplicado'))
            self.assertEqual(novo.read_bytes(), b'musica nova')

    def test_destinos_simultaneos_criados_sem_sobrescrever(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            origens = [base / f'tmp{i}' for i in range(8)]
            for i, origem in enumerate(origens): origem.write_bytes((str(i) * 10000).encode())
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                resultados = list(pool.map(lambda p: salvar_sem_sobrescrever(p, base / 'Faixa.mp3'), origens))
            self.assertEqual(len({x[0] for x in resultados}), 8)
            self.assertEqual({x[0].read_bytes() for x in resultados}, {(str(i) * 10000).encode() for i in range(8)})

    def test_erro_de_copia_preserva_origem_e_remove_parcial(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d); origem = base / 'origem'; origem.write_bytes(b'dados de audio')
            alvo = base / 'Música.mp3'
            with patch('shutil.copyfileobj', side_effect=OSError('disco cheio')):
                with self.assertRaises(OSError): salvar_sem_sobrescrever(origem, alvo)
            self.assertEqual(origem.read_bytes(), b'dados de audio')
            self.assertFalse(alvo.exists())

    def test_modelo_antigo_nao_muda_pasta_do_usuario(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            arquivo = Path(d) / 'config.json'
            arquivo.write_text(json.dumps({'pasta_saida': str(Path(d) / 'usb'),
                                            'template_organizacao':'{artista}/{album}/{titulo}.mp3'}))
            cfg = Config(arquivo)
            self.assertEqual(cfg.pasta_saida, Path(d) / 'usb')
            # A preferência anterior é conservada, porém o pipeline usa sempre a raiz.
            self.assertEqual(cfg.get('template_organizacao'), '{artista}/{album}/{titulo}.mp3')
