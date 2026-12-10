# Syntetyczne nagranie do prób instalacji

Plik publication.wav zawiera cztery zdania z dotychczasowych generatorów
selftest.wav. Wygenerowano je lokalnie w eSpeak NG 1.52.0, na przemian głosami
pl+m3 i pl+f3, z prędkością 135 słów na minutę. Wynik przekonwertowano na
monofoniczny PCM 16-bit, 16 kHz, z 4,5 s ciszy po każdej wypowiedzi.
Dłuższe przerwy dają mowę po 30. sekundzie, aby sprawdzić częściową kontrolę.
Nagranie nie zawiera głosów prawdziwych osób ani danych badawczych.
Do paczki trafia wyłącznie wynik syntezy. Generator eSpeak NG korzysta z GPL-3.0-or-later.

SHA-256 publication.wav

    78dad6d29ce8f9aa9faccf970db417cddae9127ed9ad6ee2316f40a909dd508a

Próba ASR wykorzystuje Whisper tiny w konwersji Systran do CTranslate2
(rewizja d90ca5fe260221311c53c58e660288d3deb8d356, MIT). Model pobiera się
oddzielnie, według adresów i sum w resources/models.lock.json. Oczekujemy co
najmniej dziesięciu rozpoznanych słów i słów z przynajmniej dwóch grup
odnoszących się do pracy, zawodu, lat albo czerwca. Tekst ręcznej poprawki
oraz oznaczenie odsłuchu są sprawdzane dokładnie.
