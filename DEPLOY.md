# Public link banana (free)

Lagbhag 15–20 minute. Aapko do free account chahiye: **GitHub** aur **Streamlit Community Cloud**.

## 1. GitHub par code daalein

1. [github.com/signup](https://github.com/signup) par account banayein (pehle se hai to chhod dein).
2. [desktop.github.com](https://desktop.github.com) se **GitHub Desktop** install karke usi account se sign in karein.
3. GitHub Desktop me: **File → Add local repository** → ye project folder chunein (jisme `app.py` hai).
4. Wo kahega ki ye repository nahi hai. **create a repository** link dabayein, phir **Create repository**.
5. Upar **Publish repository** dabayein. "Keep this code private" rakhna ya hatana aapki marzi hai
   (private repo se bhi app deploy ho sakta hai).

`.gitignore` ki wajah se `secrets.toml` (aapki key wali file) upload nahi hoti.

## 2. Streamlit par deploy karein

1. [share.streamlit.io](https://share.streamlit.io) kholein → **Continue with GitHub**.
2. **Create app** → GitHub repo se deploy wala option chunein.
3. Repository: abhi banayi hui repo. Branch: `main`. Main file path: `app.py`.
4. **Advanced settings** → Python version **3.12**.
5. Usi jagah **Secrets** box me ye likhein (apni key ke saath):

   ```toml
   GROQ_API_KEY = "yahan-apni-key"
   AI_CALLS_PER_SESSION = "20"
   AI_CALLS_PER_DAY = "200"
   ```

   Key **sirf isi box me** daalein, kisi file ya chat me nahi.
   Agar aap chahte hain ki har user apni key laaye, to `GROQ_API_KEY` wali line na likhein.
6. **Deploy** dabayein. Kuch minute me `https://....streamlit.app` link mil jayega.

## 3. Link share karne se pehle jaanchein

- [ ] Link kholkar **Load Sample Sales Data** chalta hai.
- [ ] **AI Agent** tab me ek sawal ka jawab aata hai.
- [ ] Excel aur HTML dono download hote hain aur khulte hain.
- [ ] App ki sharing setting me app **public** hai (private repo se bane app me ise check karein).

## Baad me badlav

GitHub Desktop me **Commit to main** → **Push origin** dabayein. App apne aap update ho jaata hai.

## Dhyan rakhein

- Users ki file Streamlit ke server par process hoti hai. AI chalu ho to summary AI service ko bhi jaati hai.
  Bahut sensitive data (Aadhaar, bank details, customer phone list) public app me na daalne ko kahein.
- Aapki shared key ki free limit sab users me batti hai.
- Kuch din koi na aaye to free app so jaata hai; link kholne par **wake up** button dabana padta hai.
